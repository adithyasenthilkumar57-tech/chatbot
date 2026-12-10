"""ECHO Local Desktop Agent configuration, secure local token persistence, and approved roots."""

from functools import lru_cache
import json
from pathlib import Path
import secrets
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(AGENT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    echo_agent_host: str = Field(default="127.0.0.1", alias="ECHO_AGENT_HOST")
    echo_agent_port: int = Field(default=8765, alias="ECHO_AGENT_PORT")
    echo_backend_url: str = Field(default="http://127.0.0.1:8000", alias="ECHO_BACKEND_URL")
    echo_agent_allowed_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://127.0.0.1:8000,tauri://localhost,http://tauri.localhost",
        alias="ECHO_AGENT_ALLOWED_ORIGINS",
    )
    echo_agent_token: str | None = Field(default=None, alias="ECHO_AGENT_TOKEN")
    echo_backend_agent_secret: str | None = Field(default=None, alias="ECHO_BACKEND_AGENT_SECRET")
    echo_agent_data_dir: str = Field(default=str(AGENT_DIR / "data"), alias="ECHO_AGENT_DATA_DIR")

    @property
    def data_path(self) -> Path:
        p = Path(self.echo_agent_data_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip() for o in self.echo_agent_allowed_origins.split(",") if o.strip()]

    def load_or_create_credentials(self) -> dict[str, str]:
        """Load or generate cryptographic local agent token cleanly without committing secrets."""
        creds_file = self.data_path / "agent_credentials.json"
        if creds_file.exists():
            try:
                data = json.loads(creds_file.read_text(encoding="utf-8"))
                if data.get("agent_token"):
                    return data
            except Exception:
                pass
        token = self.echo_agent_token or secrets.token_urlsafe(32)
        payload = {
            "agent_token": token,
            "agent_id": f"win-agent-{secrets.token_hex(4)}",
        }
        creds_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload


@lru_cache(maxsize=1)
def get_agent_settings() -> AgentSettings:
    s = AgentSettings()
    _ = s.data_path
    return s
