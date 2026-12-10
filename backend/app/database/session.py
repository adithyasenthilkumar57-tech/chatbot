"""Async database engine & session factory supporting PostgreSQL+asyncpg and local SQLite+aiosqlite."""

import asyncio
from collections.abc import AsyncGenerator
import os
import weakref
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import IS_VERCEL, get_settings


def _create_engine() -> AsyncEngine:
    settings = get_settings()
    settings.ensure_runtime_dirs()

    db_url = settings.normalized_database_url
    connect_args = settings.database_connect_args
    engine_kwargs: dict = {
        "echo": False,
        "future": True,
        "connect_args": connect_args,
    }
    if IS_VERCEL:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_pre_ping"] = True

    eng = create_async_engine(db_url, **engine_kwargs)

    if db_url.startswith("sqlite"):
        @event.listens_for(eng.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            cursor.close()

    return eng


engine: AsyncEngine = _create_engine()
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


_db_ready = False
_loop_locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()


def _get_loop_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _loop_locks.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _loop_locks[loop] = lock
    return lock


async def ensure_db_ready() -> None:
    """Guarantee tables, schema migrations, and built-in characters exist even when serverless runtimes skip ASGI lifespan."""
    global _db_ready
    settings = get_settings()
    db_url = settings.normalized_database_url

    # On Vercel ephemeral /tmp SQLite, verify the tables actually exist on disk before trusting cached flag
    if _db_ready and db_url.startswith("sqlite"):
        sqlite_path = db_url.replace("sqlite+aiosqlite:///", "")
        if sqlite_path != ":memory:" and not os.path.exists(sqlite_path):
            _db_ready = False

    if _db_ready:
        return

    async with _get_loop_lock():
        if _db_ready and (not db_url.startswith("sqlite") or os.path.exists(db_url.replace("sqlite+aiosqlite:///", ""))):
            return
        await init_db_models()
        from app.services.seed import seed_builtin_characters

        async with AsyncSessionLocal() as session:
            await seed_builtin_characters(session)
        _db_ready = True


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    await ensure_db_ready()
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


_USER_SETTINGS_NEW_COLUMNS = [
    ("ai_provider", "VARCHAR(32) NOT NULL DEFAULT 'gemini'"),
    ("provider_mode", "VARCHAR(16) NOT NULL DEFAULT 'auto'"),
    ("fallback_provider", "VARCHAR(32) NOT NULL DEFAULT 'groq'"),
    ("provider_priority_json", "TEXT NOT NULL DEFAULT '[\"gemini\",\"groq\",\"ollama\"]'"),
    ("encrypted_groq_api_key", "TEXT"),
    ("groq_key_hint", "VARCHAR(32)"),
    ("preferred_groq_model", "VARCHAR(96)"),
    ("ollama_base_url", "VARCHAR(255) NOT NULL DEFAULT 'http://localhost:11434'"),
    ("ollama_model", "VARCHAR(120)"),
    ("auto_fallback_enabled", "BOOLEAN NOT NULL DEFAULT 1"),
    ("local_llm_base_url", "VARCHAR(255)"),
    ("local_llm_model", "VARCHAR(120)"),
    ("echo_mode", "VARCHAR(32) NOT NULL DEFAULT 'auto'"),
    ("camera_privacy_locked", "BOOLEAN NOT NULL DEFAULT 1"),
]


async def init_db_models() -> None:
    """Create tables and idempotently migrate new columns on existing local databases."""
    from app.database.base import Base
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Ensure columns added in v1.1 exist if upgrading an existing SQLite/Postgres DB
        dialect = conn.dialect.name
        if dialect == "sqlite":
            res = await conn.execute(text("PRAGMA table_info(user_settings)"))
            existing_cols = {row[1] for row in res.fetchall()}
            for col_name, col_def in _USER_SETTINGS_NEW_COLUMNS:
                if col_name not in existing_cols:
                    await conn.execute(
                        text(f"ALTER TABLE user_settings ADD COLUMN {col_name} {col_def}")
                    )
        elif dialect == "postgresql":
            for col_name, col_def in _USER_SETTINGS_NEW_COLUMNS:
                pg_def = col_def.replace("DEFAULT 1", "DEFAULT TRUE")
                await conn.execute(
                    text(
                        f"ALTER TABLE user_settings ADD COLUMN IF NOT EXISTS {col_name} {pg_def}"
                    )
                )
