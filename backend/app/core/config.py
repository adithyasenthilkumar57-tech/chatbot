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

# Verified retired/decommissioned Groq model IDs (never offered as defaults or active choices)
DEPRECATED_GROQ_MODELS: frozenset[str] = frozenset(
    {
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "qwen/qwen3-32b",
        "qwen/qwen3.6-27b",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "meta-llama/llama-4-maverick-17b-16e-instruct",
        "llama3-70b-8192",
        "llama3-8b-8192",
        "llama3-groq-70b-8192-tool-use-preview",
        "llama3-groq-8b-8192-tool-use-preview",
        "llama-3.1-70b-versatile",
        "llama-3.2-90b-vision-preview",
        "mixtral-8x7b-32768",
        "gemma2-9b-it",
        "deepseek-r1-distill-llama-70b",
        "groq/compound",
        "groq/compound-mini",
    }
)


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
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fast_model: str = "gemini-3.5-flash-lite"
    gemini_reasoning_model: str = "gemini-4-carbon"
    gemini_live_model: str = "gemini-4-live"
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    gemini_stt_model: str = "gemini-3.5-transcribe"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_timeout_seconds: int = 45

    # Groq + Gemini Multi-Provider Routing (strictly backend-only; manual user provider/model choice)
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-120b", alias="GROQ_MODEL")
    ai_provider_mode: Literal["auto", "manual"] = Field(default="manual", alias="AI_PROVIDER_MODE")
    ai_primary_provider: Literal["gemini", "groq", "ollama", "local_llm", "custom_finetuned"] = Field(
        default="groq", alias="AI_PRIMARY_PROVIDER"
    )
    ai_fallback_provider: Literal["gemini", "groq", "ollama", "none"] = Field(
        default="none", alias="AI_FALLBACK_PROVIDER"
    )
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str | None = Field(default=None, alias="OLLAMA_MODEL")

    # Security & Auth
    echo_jwt_secret: str = "echo-dev-insecure-jwt-secret-replace-before-prod-32bytes"
    echo_encryption_key: str = "echo-dev-insecure-enc-secret-replace-before-prod-32bytes"
    echo_access_token_expire_minutes: int = 1440
    echo_local_auto_workspace: bool = Field(default=(not IS_VERCEL), alias="ECHO_LOCAL_AUTO_WORKSPACE")
    echo_admin_emails: str = Field(default="", alias="ECHO_ADMIN_EMAILS")
    echo_ai_rate_limit_per_minute: int = Field(
        default=30, alias="ECHO_AI_RATE_LIMIT_PER_MINUTE", ge=5, le=300
    )

    # Supabase Auth & Private Storage (never expose service-role key to frontend)
    supabase_url: str | None = Field(default=None, alias="SUPABASE_URL")
    supabase_publishable_key: str | None = Field(default=None, alias="SUPABASE_PUBLISHABLE_KEY")
    supabase_anon_key: str | None = Field(default=None, alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str | None = Field(default=None, alias="SUPABASE_SERVICE_ROLE_KEY")
    supabase_storage_bucket: str = Field(
        default="echo-trust-documents", alias="SUPABASE_STORAGE_BUCKET"
    )
    echo_document_retention_days: int = Field(
        default=30, alias="ECHO_DOCUMENT_RETENTION_DAYS", ge=1, le=365
    )

    # Optional External URL Reputation Connectors (permitted APIs only; optional)
    google_safe_browsing_api_key: str | None = Field(
        default=None, alias="GOOGLE_SAFE_BROWSING_API_KEY"
    )
    virustotal_api_key: str | None = Field(default=None, alias="VIRUSTOTAL_API_KEY")
    urlhaus_auth_key: str | None = Field(default=None, alias="URLHAUS_AUTH_KEY")

    # Private Google Sheets Activity Logging (Google Apps Script Web App)
    google_sheets_web_app_url: str | None = Field(
        default=None, alias="GOOGLE_SHEETS_WEB_APP_URL"
    )
    google_sheets_shared_secret: str | None = Field(
        default=None, alias="GOOGLE_SHEETS_SHARED_SECRET"
    )

    # Local Desktop Agent Relay
    echo_desktop_agent_url: str = Field(default="http://127.0.0.1:8765", alias="ECHO_DESKTOP_AGENT_URL")
    echo_backend_agent_secret: str | None = Field(default=None, alias="ECHO_BACKEND_AGENT_SECRET")

    # Database (defaults to async SQLite locally or /tmp on Vercel; PostgreSQL+asyncpg in production)
    database_url: str = f"sqlite+aiosqlite:///{(DEFAULT_DATA_DIR / 'echo.db').as_posix()}"
    postgres_url: str | None = Field(default=None, alias="POSTGRES_URL")
    postgres_prisma_url: str | None = Field(default=None, alias="POSTGRES_PRISMA_URL")
    postgres_url_non_pooling: str | None = Field(default=None, alias="POSTGRES_URL_NON_POOLING")
    database_url_unpooled: str | None = Field(default=None, alias="DATABASE_URL_UNPOOLED")
    neon_database_url: str | None = Field(default=None, alias="NEON_DATABASE_URL")

    # Optional Redis
    redis_url: str | None = None

    # Storage & Rate limiting
    echo_storage_dir: str = str(DEFAULT_DATA_DIR / "storage")
    echo_max_upload_mb: int = 25
    echo_rate_limit_per_minute: int = 90

    @field_validator(
        "gemini_api_key",
        "google_api_key",
        "groq_api_key",
        "supabase_url",
        "supabase_publishable_key",
        "supabase_anon_key",
        "supabase_service_role_key",
        "google_safe_browsing_api_key",
        "virustotal_api_key",
        "urlhaus_auth_key",
        "google_sheets_web_app_url",
        "google_sheets_shared_secret",
        mode="before",
    )
    @classmethod
    def _clean_placeholder_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned or cleaned in {
            "your_key_here",
            "your_gemini_api_key_here",
            "your_groq_api_key_here",
            "YOUR_NEW_GROQ_API_KEY",
            "YOUR_GROQ_API_KEY",
            "sb_publishable_your_key_here",
            "sb_secret_your_service_role_key_here",
            "https://your-project-ref.supabase.co",
            "https://script.google.com/macros/s/YOUR_SCRIPT_ID/exec",
            "your_google_sheets_shared_secret_here",
            "REPLACE_ME_SHARED_SECRET",
            "REPLACE_ME",
            "none",
            "null",
        }:
            return None
        return cleaned

    @field_validator("groq_model", mode="before")
    @classmethod
    def _clean_deprecated_groq_model(cls, value: str | None) -> str:
        cleaned = (value or "").strip()
        if not cleaned or cleaned.lower() in DEPRECATED_GROQ_MODELS:
            return "openai/gpt-oss-120b"
        return cleaned

    @property
    def active_gemini_api_key(self) -> str | None:
        """Return the configured server-level Gemini API key if valid."""
        raw = (
            self.gemini_api_key
            or self.google_api_key
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or os.environ.get("GOOGLE_GEMINI_API_KEY")
        )
        return self._clean_placeholder_key(raw)

    @property
    def active_groq_api_key(self) -> str | None:
        """Return the configured server-level Groq API key if valid."""
        raw = self.groq_api_key or os.environ.get("GROQ_API_KEY")
        return self._clean_placeholder_key(raw)

    @property
    def admin_emails_set(self) -> set[str]:
        """Return lowercase email addresses granted administrator management access."""
        return {
            item.strip().lower()
            for item in (self.echo_admin_emails or "").split(",")
            if item.strip()
        }

    @property
    def active_supabase_url(self) -> str | None:
        """Return validated Supabase project URL without trailing slash."""
        raw = self.supabase_url or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        if not raw:
            return None
        cleaned = raw.strip().rstrip("/")
        if not cleaned or cleaned == "https://your-project-ref.supabase.co":
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return None
        return cleaned

    @property
    def active_supabase_key(self) -> str | None:
        """Return configured Supabase publishable/anon key."""
        raw = (
            self.supabase_publishable_key
            or self.supabase_anon_key
            or os.environ.get("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
            or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        )
        if not raw:
            return None
        cleaned = raw.strip()
        if not cleaned or cleaned in {"sb_publishable_your_key_here", "REPLACE_ME"}:
            return None
        return cleaned

    @property
    def is_supabase_configured(self) -> bool:
        """Return True when both Supabase URL and key are configured."""
        return bool(self.active_supabase_url and self.active_supabase_key)

    @property
    def active_supabase_service_role_key(self) -> str | None:
        """Return server-only Supabase service-role key (NEVER expose to frontend)."""
        raw = self.supabase_service_role_key or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        return self._clean_placeholder_key(raw)

    @property
    def is_supabase_storage_configured(self) -> bool:
        """Return True when Supabase URL + server service-role key + bucket are configured."""
        return bool(
            self.active_supabase_url
            and self.active_supabase_service_role_key
            and (self.supabase_storage_bucket or "").strip()
        )

    @property
    def active_google_sheets_url(self) -> str | None:
        """Return validated Google Apps Script Web App URL for private Sheets logging."""
        raw = (
            self.google_sheets_web_app_url
            or os.environ.get("GOOGLE_SHEETS_WEB_APP_URL")
        )
        if not raw:
            return None
        cleaned = raw.strip()
        if (
            not cleaned
            or cleaned == "https://script.google.com/macros/s/YOUR_SCRIPT_ID/exec"
        ):
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return None
        return cleaned

    @property
    def active_google_sheets_secret(self) -> str | None:
        """Return backend-only shared secret for Google Apps Script Web App requests."""
        raw = (
            self.google_sheets_shared_secret
            or os.environ.get("GOOGLE_SHEETS_SHARED_SECRET")
        )
        if not raw:
            return None
        cleaned = raw.strip()
        if not cleaned or cleaned in {
            "your_google_sheets_shared_secret_here",
            "REPLACE_ME_SHARED_SECRET",
            "REPLACE_ME",
        }:
            return None
        return cleaned

    @property
    def is_google_sheets_logging_enabled(self) -> bool:
        """Return True when both Google Sheets Web App URL and shared secret are configured."""
        return bool(self.active_google_sheets_url and self.active_google_sheets_secret)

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

    @field_validator(
        "postgres_url",
        "postgres_prisma_url",
        "postgres_url_non_pooling",
        "database_url_unpooled",
        "neon_database_url",
        mode="before",
    )
    @classmethod
    def _clean_optional_db_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip().strip('"').strip("'").strip()
        if not cleaned or cleaned.lower() in {"none", "null"}:
            return None
        return cleaned

    @field_validator("database_url", mode="before")
    @classmethod
    def _clean_primary_db_url(cls, value: str | None) -> str:
        is_vercel = IS_VERCEL or bool(os.environ.get("VERCEL"))
        data_dir = Path("/tmp/echo_data") if is_vercel else DEFAULT_DATA_DIR
        default_sqlite = f"sqlite+aiosqlite:///{(data_dir / 'echo.db').as_posix()}"
        if value is None:
            return default_sqlite
        cleaned = str(value).strip().strip('"').strip("'").strip()
        if not cleaned or cleaned.lower() in {"none", "null"}:
            return default_sqlite
        return cleaned

    @property
    def raw_database_url(self) -> str:
        """Resolve explicit DATABASE_URL or Vercel/Neon/Supabase POSTGRES_URL fallbacks."""
        is_vercel = IS_VERCEL or bool(os.environ.get("VERCEL"))
        data_dir = Path("/tmp/echo_data") if is_vercel else DEFAULT_DATA_DIR
        default_sqlite = f"sqlite+aiosqlite:///{(data_dir / 'echo.db').as_posix()}"
        static_default = f"sqlite+aiosqlite:///{(DEFAULT_DATA_DIR / 'echo.db').as_posix()}"
        if self.database_url and self.database_url not in {default_sqlite, static_default}:
            candidate_primary = self.database_url.strip()
            if is_vercel and candidate_primary.startswith("sqlite"):
                parsed_sqlite = urlparse(candidate_primary)
                if parsed_sqlite.path not in {"", "/:memory:"} and not parsed_sqlite.path.startswith(
                    ("/tmp/", "//tmp/")
                ):
                    return default_sqlite
            return candidate_primary
        for candidate in (
            self.postgres_url,
            self.postgres_prisma_url,
            self.postgres_url_non_pooling,
            self.database_url_unpooled,
            self.neon_database_url,
        ):
            if candidate and candidate.strip():
                return candidate.strip()
        return default_sqlite

    @property
    def normalized_database_url(self) -> str:
        """Convert postgres:// or postgresql:// URLs to postgresql+asyncpg:// and strip incompatible SSL query args."""
        raw = self.raw_database_url
        if raw.startswith("postgres://"):
            raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
        elif raw.startswith("postgresql+psycopg2://"):
            raw = "postgresql+asyncpg://" + raw[len("postgresql+psycopg2://") :]
        elif raw.startswith("postgresql+psycopg://"):
            raw = "postgresql+asyncpg://" + raw[len("postgresql+psycopg://") :]
        elif raw.startswith("postgresql://") and "+asyncpg" not in raw:
            raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]

        if raw.startswith("postgresql+asyncpg://"):
            parsed = urlparse(raw)
            qs = parse_qs(parsed.query, keep_blank_values=True)
            for unsupported in ("sslmode", "channel_binding", "supa", "pgbouncer", "options"):
                qs.pop(unsupported, None)
            clean_query = urlencode({k: v[-1] for k, v in qs.items()})
            return urlunparse(parsed._replace(query=clean_query))
        return raw

    @property
    def database_connect_args(self) -> dict:
        raw = self.raw_database_url
        url = self.normalized_database_url
        is_vercel = IS_VERCEL or bool(os.environ.get("VERCEL"))
        if url.startswith("sqlite"):
            return {"check_same_thread": False, "timeout": 30}
        if url.startswith("postgresql+asyncpg://"):
            parsed = urlparse(raw)
            qs = parse_qs(parsed.query)
            host = (parsed.hostname or "").lower()
            ssl_mode = (qs.get("sslmode") or [""])[0].lower()
            args: dict = {}
            if ssl_mode != "disable" and (
                ssl_mode in {"require", "verify-ca", "verify-full", "prefer", "allow"}
                or is_vercel
                or "neon.tech" in host
                or "supabase" in host
                or "vercel-storage" in host
            ):
                args["ssl"] = "require"
            is_pooler = (
                is_vercel
                or "-pooler" in host
                or parsed.port == 6543
                or "pgbouncer" in qs
                or "supa" in qs
            )
            if is_pooler:
                args["statement_cache_size"] = 0
            if is_vercel:
                args["timeout"] = 8
            return args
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
