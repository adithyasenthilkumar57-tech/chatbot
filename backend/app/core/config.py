"""ECHO Backend Configuration & Environment Validation."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]
IS_VERCEL = bool(os.environ.get("VERCEL"))
DEFAULT_DATA_DIR = Path("/tmp/echo_data") if IS_VERCEL else (BACKEND_DIR / "data")


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment
    echo_env: Literal["development", "staging", "production", "test"] = (
        "production" if IS_VERCEL else "development"
    )
    echo_api_host: str = "127.0.0.1"
    echo_api_port: int = 8000
    echo_cors_origins: str = (
        "http://localhost:3000,http://127.0.0.1:3000,tauri://localhost,http://tauri.localhost"
    )

    # Google Gemini API (never expose to frontend)
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    google_api_key: str | None = Field(default=None, alias="GOOGLE_API_KEY")
    gemini_model: str = "gemini-4-hydrogen"
    gemini_fast_model: str = "gemini-3.8-flash"
    gemini_reasoning_model: str = "gemini-4-carbon"
    gemini_live_model: str = "gemini-4-live"
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    gemini_stt_model: str = "gemini-3.5-transcribe"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_timeout_seconds: int = 45

    # Groq API & Multi-Provider Routing (strictly backend-only; free-tier first)
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_MODEL")
    ai_provider_mode: Literal["auto", "manual"] = Field(default="auto", alias="AI_PROVIDER_MODE")
    ai_primary_provider: Literal["gemini", "groq", "ollama", "local_llm", "custom_finetuned"] = Field(
        default="gemini", alias="AI_PRIMARY_PROVIDER"
    )
    ai_fallback_provider: Literal["gemini", "groq", "ollama", "none"] = Field(
        default="groq", alias="AI_FALLBACK_PROVIDER"
    )
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str | None = Field(default=None, alias="OLLAMA_MODEL")

    # Security & Auth
    echo_jwt_secret: str = "echo-dev-insecure-jwt-secret-replace-before-prod-32bytes"
    echo_encryption_key: str = "echo-dev-insecure-enc-secret-replace-before-prod-32bytes"
    echo_access_token_expire_minutes: int = 1440
    echo_local_auto_workspace: bool = Field(default=(not IS_VERCEL), alias="ECHO_LOCAL_AUTO_WORKSPACE")

    # Local Desktop Agent Relay
    echo_desktop_agent_url: str = Field(default="http://127.0.0.1:8765", alias="ECHO_DESKTOP_AGENT_URL")
    echo_backend_agent_secret: str | None = Field(default=None, alias="ECHO_BACKEND_AGENT_SECRET")

    # Database (defaults to async SQLite locally or /tmp on Vercel; PostgreSQL+asyncpg in production)
    database_url: str = f"sqlite+aiosqlite:///{(DEFAULT_DATA_DIR / 'echo.db').as_posix()}"
    postgres_url: str | None = Field(default=None, alias="POSTGRES_URL")
    postgres_prisma_url: str | None = Field(default=None, alias="POSTGRES_PRISMA_URL")

    # Optional Redis
    redis_url: str | None = None

    # Storage & Rate limiting
    echo_storage_dir: str = str(DEFAULT_DATA_DIR / "storage")
    echo_max_upload_mb: int = 25
    echo_rate_limit_per_minute: int = 90

    @field_validator("gemini_api_key", "google_api_key", "groq_api_key", mode="before")
    @classmethod
    def _clean_placeholder_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned or cleaned in {
            "your_key_here",
            "YOUR_NEW_GROQ_API_KEY",
            "YOUR_GROQ_API_KEY",
            "REPLACE_ME",
            "none",
            "null",
        }:
            return None
        return cleaned

    @property
    def active_gemini_api_key(self) -> str | None:
        """Return the configured server-level Gemini API key if valid."""
        return self.gemini_api_key or self.google_api_key

    @property
    def active_groq_api_key(self) -> str | None:
        """Return the configured server-level Groq API key if valid."""
        return self.groq_api_key

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [o.strip() for o in self.echo_cors_origins.split(",") if o.strip()]
        vercel_url = os.environ.get("VERCEL_URL")
        if vercel_url:
            origins.append(f"https://{vercel_url.strip()}")
        vercel_prod_url = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
        if vercel_prod_url:
            origins.append(f"https://{vercel_prod_url.strip()}")
        return list(dict.fromkeys(origins))

    @property
    def storage_path(self) -> Path:
        path = Path(self.echo_storage_dir)
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            path = Path("/tmp/echo_data/storage")
            path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def raw_database_url(self) -> str:
        """Resolve explicit DATABASE_URL or Vercel/Neon POSTGRES_URL fallbacks."""
        default_sqlite = f"sqlite+aiosqlite:///{(DEFAULT_DATA_DIR / 'echo.db').as_posix()}"
        if self.database_url and self.database_url != default_sqlite:
            return self.database_url.strip()
        for candidate in (self.postgres_url, self.postgres_prisma_url):
            if candidate and candidate.strip():
                return candidate.strip()
        return self.database_url

    @property
    def normalized_database_url(self) -> str:
        """Convert postgres:// or postgresql:// URLs to postgresql+asyncpg:// and strip incompatible SSL query args."""
        raw = self.raw_database_url
        if raw.startswith("postgres://"):
            raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
        elif raw.startswith("postgresql://") and "+asyncpg" not in raw:
            raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]

        if raw.startswith("postgresql+asyncpg://"):
            parsed = urlparse(raw)
            qs = parse_qs(parsed.query, keep_blank_values=True)
            for unsupported in ("sslmode", "channel_binding", "supa", "pgbouncer"):
                qs.pop(unsupported, None)
            clean_query = urlencode({k: v[-1] for k, v in qs.items()})
            return urlunparse(parsed._replace(query=clean_query))
        return raw

    @property
    def database_connect_args(self) -> dict:
        raw = self.raw_database_url
        url = self.normalized_database_url
        if url.startswith("sqlite"):
            return {"check_same_thread": False}
        if url.startswith("postgresql+asyncpg://"):
            parsed = urlparse(raw)
            qs = parse_qs(parsed.query)
            ssl_mode = (qs.get("sslmode") or [""])[0].lower()
            if ssl_mode in {"require", "verify-ca", "verify-full", "prefer"} or IS_VERCEL:
                return {"ssl": "require"}
        return {}

    @property
    def is_postgres(self) -> bool:
        return self.normalized_database_url.startswith("postgresql")

    def ensure_runtime_dirs(self) -> None:
        try:
            DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        except OSError:
            Path("/tmp/echo_data").mkdir(parents=True, exist_ok=True)
        _ = self.storage_path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_runtime_dirs()
    return settings
