"""Origin/CSRF validation, short-lived Bearer verification, path safety & command guards for Desktop Agent."""

from pathlib import Path
import secrets
from fastapi import Header, HTTPException, Request, status

from config import REPO_ROOT, get_agent_settings


_SENSITIVE_PATH_PARTS = {".ssh", ".gnupg", ".aws", ".kube", "system32", "syswow64", "windows", "program files"}
_BLOCKED_FILENAMES = {".env", ".env.local", "id_rsa", "id_ed25519", "agent_credentials.json"}


def verify_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin:
        allowed = set(get_agent_settings().allowed_origins)
        if origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Origin '{origin}' is not authorized to access ECHO Desktop Agent.",
            )


def get_approved_roots() -> list[Path]:
    home = Path.home()
    candidates = [
        REPO_ROOT.resolve(),
        (get_agent_settings().data_path / "sandbox").resolve(),
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Projects",
    ]
    roots = []
    for p in candidates:
        p_res = p.resolve()
        if p_res.exists() or p_res.parent.name == "data":
            p_res.mkdir(parents=True, exist_ok=True)
            roots.append(p_res)
    return roots


def validate_safe_path(raw_path: str, *, allow_create: bool = False) -> Path:
    """Resolve user path strictly within approved user roots; block OS internals & private keys/.env."""
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError("Path cannot be empty.")

    candidate = Path(cleaned)
    if not candidate.is_absolute():
        candidate = (REPO_ROOT / candidate).resolve()
    else:
        candidate = candidate.resolve()

    if candidate.name.lower() in _BLOCKED_FILENAMES:
        raise ValueError(f"Access to sensitive file '{candidate.name}' is restricted.")
    if any(part.lower() in _SENSITIVE_PATH_PARTS for part in candidate.parts):
        raise ValueError(f"Access to protected system or credential path '{candidate}' is denied.")

    roots = get_approved_roots()
    if not any(root == candidate or root in candidate.parents for root in roots):
        raise ValueError(
            f"Path '{candidate}' is outside ECHO Desktop Agent approved directories (Repo, Desktop, Documents, Downloads, Projects)."
        )
    if not allow_create and not candidate.exists():
        raise FileNotFoundError(f"Path not found: {candidate}")
    return candidate


def verify_agent_token(authorization: str | None = Header(default=None)) -> str:
    creds = get_agent_settings().load_or_create_credentials()
    expected = creds["agent_token"]
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Desktop Agent token.")
    supplied = authorization.split(" ", 1)[1].strip()
    if not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Desktop Agent token.")
    return supplied
