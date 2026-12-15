"""Async database engine & session factory supporting PostgreSQL+asyncpg and local SQLite+aiosqlite."""

import asyncio
from collections.abc import AsyncGenerator
import os
import weakref
from sqlalchemy import event, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.ai.models_registry import DEPRECATED_GEMINI_MODELS, DEPRECATED_GROQ_MODELS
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
            cursor.execute("PRAGMA busy_timeout=15000")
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


_last_db_error: str | None = None


def _format_db_error(exc: Exception) -> str:
    """Return a concise, credential-safe diagnostic message for database initialization failures."""
    err_name = type(exc).__name__
    msg = str(exc) or err_name
    lower_msg = f"{err_name} {msg}".lower()
    if any(tok in lower_msg for tok in ("readonly", "permission", "unable to open database file")):
        return (
            f"Database storage error ({err_name}): storage path is not writable. "
            "Set a PostgreSQL DATABASE_URL or POSTGRES_URL in Vercel Environment Variables."
        )
    if any(
        tok in lower_msg
        for tok in (
            "connectionrefused",
            "connect",
            "timeout",
            "getaddrinfo",
            "name or service not known",
            "password",
            "authentication",
            "ssl",
            "pg_hba",
            "does not exist",
            "duplicatepreparedstatement",
        )
    ):
        return (
            f"Database connection failed ({err_name}). "
            "Verify DATABASE_URL / POSTGRES_URL, database availability, and SSL/pooler settings."
        )
    return f"Database initialization error ({err_name})."


async def safe_ensure_db_ready() -> tuple[bool, str | None]:
    """Initialize DB tables without crashing ASGI lifespan; report structured diagnostics on failure."""
    global _last_db_error
    try:
        await ensure_db_ready()
        _last_db_error = None
        return True, None
    except Exception as exc:
        _last_db_error = _format_db_error(exc)
        return False, _last_db_error


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    ok, db_err = await safe_ensure_db_ready()
    if not ok:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=db_err or "Database unavailable.",
        )
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


_USER_SETTINGS_NEW_COLUMNS = [
    ("ai_provider", "VARCHAR(32) NOT NULL DEFAULT 'groq'"),
    ("provider_mode", "VARCHAR(16) NOT NULL DEFAULT 'manual'"),
    ("fallback_provider", "VARCHAR(32) NOT NULL DEFAULT 'none'"),
    ("provider_priority_json", "TEXT NOT NULL DEFAULT '[\"groq\",\"gemini\"]'"),
    ("default_provider_v2", "BOOLEAN NOT NULL DEFAULT 0"),
    ("manual_routing_v3", "BOOLEAN NOT NULL DEFAULT 0"),
    ("groq_models_v4", "BOOLEAN NOT NULL DEFAULT 0"),
    ("encrypted_groq_api_key", "TEXT"),
    ("groq_key_hint", "VARCHAR(32)"),
    ("preferred_groq_model", "VARCHAR(96)"),
    ("ollama_base_url", "VARCHAR(255) NOT NULL DEFAULT 'http://localhost:11434'"),
    ("ollama_model", "VARCHAR(120)"),
    ("auto_fallback_enabled", "BOOLEAN NOT NULL DEFAULT 0"),
    ("local_llm_base_url", "VARCHAR(255)"),
    ("local_llm_model", "VARCHAR(120)"),
    ("echo_mode", "VARCHAR(32) NOT NULL DEFAULT 'auto'"),
    ("camera_privacy_locked", "BOOLEAN NOT NULL DEFAULT 1"),
]


async def init_db_models() -> None:
    """Create tables and idempotently migrate new columns on existing local databases."""
    from app.database.base import Base
    import app.models  # noqa: F401
    from app.models.user import UserSettings

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Ensure columns added in v1.1 exist if upgrading an existing SQLite/Postgres DB
        dialect = conn.dialect.name
        if dialect == "sqlite":
            res_users = await conn.execute(text("PRAGMA table_info(users)"))
            user_cols = {row[1] for row in res_users.fetchall()}
            if "supabase_user_id" not in user_cols:
                await conn.execute(
                    text("ALTER TABLE users ADD COLUMN supabase_user_id VARCHAR(64)")
                )
            if "is_admin" not in user_cols:
                await conn.execute(
                    text("ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT 0")
                )
            await conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_user_id ON users (supabase_user_id)"
                )
            )

            res = await conn.execute(text("PRAGMA table_info(user_settings)"))
            existing_cols = {row[1] for row in res.fetchall()}
            for col_name, col_def in _USER_SETTINGS_NEW_COLUMNS:
                if col_name not in existing_cols:
                    await conn.execute(
                        text(f"ALTER TABLE user_settings ADD COLUMN {col_name} {col_def}")
                    )
            await conn.execute(
                text(
                    "UPDATE user_settings SET ai_provider = 'groq', fallback_provider = 'gemini', "
                    "provider_priority_json = '[\"groq\",\"gemini\",\"ollama\"]', default_provider_v2 = 1 "
                    "WHERE default_provider_v2 = 0 AND ai_provider = 'gemini' AND fallback_provider = 'groq'"
                )
            )
            await conn.execute(
                text("UPDATE user_settings SET default_provider_v2 = 1 WHERE default_provider_v2 = 0")
            )
            await conn.execute(
                text(
                    "UPDATE user_settings SET provider_mode = 'manual', fallback_provider = 'none', "
                    "auto_fallback_enabled = 0, provider_priority_json = '[\"groq\",\"gemini\"]', manual_routing_v3 = 1 "
                    "WHERE manual_routing_v3 = 0"
                )
            )
        elif dialect == "postgresql":
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS supabase_user_id VARCHAR(64)")
            )
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE")
            )
            await conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_user_id ON users (supabase_user_id)"
                )
            )
            for col_name, col_def in _USER_SETTINGS_NEW_COLUMNS:
                if col_name == "provider_priority_json":
                    pg_def = "JSON NOT NULL DEFAULT '[\"groq\",\"gemini\"]'::json"
                elif col_name in {"default_provider_v2", "manual_routing_v3", "groq_models_v4", "auto_fallback_enabled"}:
                    pg_def = "BOOLEAN NOT NULL DEFAULT FALSE"
                else:
                    pg_def = col_def.replace("DEFAULT 1", "DEFAULT TRUE")
                await conn.execute(
                    text(
                        f"ALTER TABLE user_settings ADD COLUMN IF NOT EXISTS {col_name} {pg_def}"
                    )
                )
            await conn.execute(
                text(
                    "UPDATE user_settings SET ai_provider = 'groq', fallback_provider = 'none', "
                    "provider_priority_json = '[\"groq\",\"gemini\"]'::json, default_provider_v2 = TRUE "
                    "WHERE default_provider_v2 = FALSE AND ai_provider = 'gemini' AND fallback_provider = 'groq'"
                )
            )
            await conn.execute(
                text("UPDATE user_settings SET default_provider_v2 = TRUE WHERE default_provider_v2 = FALSE")
            )
            await conn.execute(
                text(
                    "UPDATE user_settings SET provider_mode = 'manual', fallback_provider = 'none', "
                    "auto_fallback_enabled = FALSE, provider_priority_json = '[\"groq\",\"gemini\"]'::json, manual_routing_v3 = TRUE "
                    "WHERE manual_routing_v3 = FALSE"
                )
            )

        # Shared cross-dialect cleanup of retired Groq/Gemini model IDs (runs once per row via groq_models_v4)
        await conn.execute(
            update(UserSettings)
            .where(
                UserSettings.groq_models_v4.is_(False),
                UserSettings.preferred_groq_model.in_(list(DEPRECATED_GROQ_MODELS)),
            )
            .values(preferred_groq_model=None)
        )
        await conn.execute(
            update(UserSettings)
            .where(
                UserSettings.groq_models_v4.is_(False),
                UserSettings.preferred_model.in_(list(DEPRECATED_GEMINI_MODELS)),
            )
            .values(preferred_model=None)
        )
        await conn.execute(
            update(UserSettings)
            .where(UserSettings.groq_models_v4.is_(False))
            .values(groq_models_v4=True)
        )
