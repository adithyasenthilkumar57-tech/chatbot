"""Private Google Sheets activity logger (Users, LoginEvents, ChatHistory) via Apps Script Web App."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import logging
import re
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

import httpx
import jwt

from app.core.config import get_settings
from app.core.logging import redact_secrets


logger = logging.getLogger("echo.google_sheets")

_RECENT_EVENT_MAX = 2048
_RECENT_EVENTS: OrderedDict[str, float] = OrderedDict()

_EXTRA_CREDENTIAL_PATTERNS = [
    re.compile(r"sb_secret_[0-9A-Za-z\-_]{12,}"),
    re.compile(r"sb_publishable_[0-9A-Za-z\-_]{12,}"),
    re.compile(r"eyJ[A-Za-z0-9\-_]{10,}\.[A-Za-z0-9\-_]{10,}\.[A-Za-z0-9\-_]{10,}"),
    re.compile(
        r"((?:password|passcode|pin|secret|token|oauth_token|service_role)\s*[:=]\s*['\"]?)[^\s'\"]+",
        re.IGNORECASE,
    ),
]


def _scrub_sensitive_text(text: str, *, max_len: int = 40000) -> str:
    """Scrub API keys, passwords, OAuth tokens, and JWTs before writing to Sheets."""
    cleaned = redact_secrets(text or "")
    for pat in _EXTRA_CREDENTIAL_PATTERNS:
        if pat.groups >= 1:
            cleaned = pat.sub(r"\1[REDACTED]", cleaned)
        else:
            cleaned = pat.sub("[REDACTED_CREDENTIAL]", cleaned)
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 16] + "... [truncated]"
    return cleaned


def _mark_event_recorded(event_id: str) -> None:
    _RECENT_EVENTS[event_id] = datetime.now(timezone.utc).timestamp()
    _RECENT_EVENTS.move_to_end(event_id)
    while len(_RECENT_EVENTS) > _RECENT_EVENT_MAX:
        _RECENT_EVENTS.popitem(last=False)


def clear_google_sheets_dedup_cache() -> None:
    """Clear local in-memory dedup cache (intended for isolated test suites)."""
    _RECENT_EVENTS.clear()


def _resolve_sheets_config() -> tuple[str, str] | None:
    settings = get_settings()
    url = settings.active_google_sheets_url
    secret = settings.active_google_sheets_secret
    if not url or not secret:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        return None
    return url, secret


async def _post_to_apps_script(
    payload: dict[str, Any],
    *,
    max_attempts: int = 3,
    timeout_seconds: float = 6.0,
) -> dict[str, Any]:
    """Send authenticated JSON POST to Apps Script Web App with bounded retries."""
    cfg = _resolve_sheets_config()
    if cfg is None:
        return {"ok": False, "skipped": True, "reason": "not_configured"}

    url, secret = cfg
    wire_payload = {**payload, "secret": secret}
    backoff_delays = (0.25, 0.75)

    for attempt in range(max_attempts):
        try:
            async with httpx.AsyncClient(
                timeout=timeout_seconds,
                follow_redirects=True,
            ) as client:
                resp = await client.post(
                    url,
                    json=wire_payload,
                    headers={"Content-Type": "application/json"},
                )

            if resp.status_code in {400, 401, 403, 404}:
                logger.warning(
                    "Google Sheets logger rejected request (%s)",
                    resp.status_code,
                )
                return {"ok": False, "status_code": resp.status_code}

            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < max_attempts - 1:
                    await asyncio.sleep(backoff_delays[min(attempt, len(backoff_delays) - 1)])
                    continue
                logger.warning(
                    "Google Sheets logger failed after retries (HTTP %s)",
                    resp.status_code,
                )
                return {"ok": False, "status_code": resp.status_code}

            try:
                body = resp.json()
            except ValueError:
                body = {"ok": resp.status_code == 200}

            if isinstance(body, dict) and body.get("ok") is False:
                code = str(body.get("code") or "")
                if code in {"UNAUTHORIZED", "BAD_REQUEST", "UNKNOWN_ACTION", "MISCONFIGURED"}:
                    logger.warning("Google Sheets Web App refused payload (%s)", code)
                    return body
                if attempt < max_attempts - 1:
                    await asyncio.sleep(backoff_delays[min(attempt, len(backoff_delays) - 1)])
                    continue
            return body if isinstance(body, dict) else {"ok": True}
        except (httpx.HTTPError, asyncio.TimeoutError) as exc:
            if attempt < max_attempts - 1:
                await asyncio.sleep(backoff_delays[min(attempt, len(backoff_delays) - 1)])
                continue
            logger.warning("Google Sheets logger unavailable (%s)", type(exc).__name__)
            return {"ok": False, "error": type(exc).__name__}
        except Exception as exc:
            logger.warning("Google Sheets logger unexpected error (%s)", type(exc).__name__)
            return {"ok": False, "error": type(exc).__name__}

    return {"ok": False, "error": "retry_exhausted"}


def build_login_event_id(
    *,
    user_id: str,
    event_type: str,
    session_hint: str | None = None,
) -> str:
    """Create a deterministic event_id when a Supabase session_id exists, else unique UUID."""
    if session_hint:
        digest = hashlib.sha256(
            f"{user_id}:{event_type}:{session_hint}".encode("utf-8")
        ).hexdigest()[:24]
        return f"login_{digest}"
    return f"login_{uuid4().hex[:24]}"


def extract_supabase_session_hint(raw_access_token: str) -> str | None:
    """Read session_id from an already-verified Supabase JWT without re-exposing the token."""
    token = (raw_access_token or "").strip()
    if not token:
        return None
    try:
        claims = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False},
        )
    except jwt.PyJWTError:
        return None
    if not isinstance(claims, dict):
        return None
    session_id = claims.get("session_id") or claims.get("sid")
    if session_id:
        return str(session_id).strip()
    return None


async def record_login_to_google_sheets(
    *,
    supabase_user_id: str | None,
    echo_user_id: str,
    email: str,
    name: str,
    provider: str,
    created_at: datetime | str | None,
    event_type: str,
    event_id: str | None = None,
) -> dict[str, Any]:
    """Upsert User and append a LoginEvents row safely without interrupting authentication."""
    if _resolve_sheets_config() is None:
        return {"ok": False, "skipped": True, "reason": "not_configured"}

    resolved_event_id = event_id or f"login_{uuid4().hex[:24]}"
    if resolved_event_id in _RECENT_EVENTS:
        return {"ok": True, "duplicate": True, "event_id": resolved_event_id}

    now_iso = datetime.now(timezone.utc).isoformat()
    created_iso = (
        created_at.isoformat()
        if isinstance(created_at, datetime)
        else (str(created_at) if created_at else now_iso)
    )
    verified_supa_id = (supabase_user_id or f"echo:{echo_user_id}").strip()

    payload = {
        "action": "record_login",
        "user": {
            "supabase_user_id": verified_supa_id,
            "email": email.lower().strip(),
            "name": _scrub_sensitive_text(name or email.split("@", 1)[0], max_len=160),
            "provider": (provider or "email").strip().lower(),
            "created_at": created_iso,
            "last_login": now_iso,
        },
        "login_event": {
            "event_id": resolved_event_id,
            "timestamp": now_iso,
            "supabase_user_id": verified_supa_id,
            "email": email.lower().strip(),
            "event_type": event_type,
        },
    }

    result = await _post_to_apps_script(payload)
    if result.get("ok"):
        _mark_event_recorded(resolved_event_id)
    return result


async def record_chat_to_google_sheets(
    *,
    event_id: str,
    supabase_user_id: str | None,
    echo_user_id: str,
    email: str,
    conversation_id: str,
    question: str,
    answer: str,
    ai_model: str,
    status_value: str = "completed",
) -> dict[str, Any]:
    """Record one completed question-answer exchange to Google Sheets without breaking chat."""
    if _resolve_sheets_config() is None:
        return {"ok": False, "skipped": True, "reason": "not_configured"}

    if event_id in _RECENT_EVENTS:
        return {"ok": True, "duplicate": True, "event_id": event_id}

    now_iso = datetime.now(timezone.utc).isoformat()
    verified_supa_id = (supabase_user_id or f"echo:{echo_user_id}").strip()

    payload = {
        "action": "record_chat",
        "event_id": event_id,
        "timestamp": now_iso,
        "supabase_user_id": verified_supa_id,
        "email": email.lower().strip(),
        "conversation_id": str(conversation_id),
        "question": _scrub_sensitive_text(question),
        "answer": _scrub_sensitive_text(answer),
        "AI_model": _scrub_sensitive_text(ai_model, max_len=160),
        "status": status_value,
    }

    result = await _post_to_apps_script(payload)
    if result.get("ok"):
        _mark_event_recorded(event_id)
    return result


async def record_investigation_to_google_sheets(
    *,
    investigation_id: str,
    user_id: str,
    investigation_type: str,
    company_name: str | None,
    status_value: str,
    overall_assessment: str,
    report_status: str = "not_generated",
) -> dict[str, Any]:
    """Log strictly privacy-safe investigation summary metadata to the `Investigations` Sheets tab.

    NEVER accepts or transmits uploaded document text, Aadhaar/PAN, OTPs, UPI PINs, bank
    credentials, recruiter contact details, or private applicant information.
    """
    if _resolve_sheets_config() is None:
        return {"ok": False, "skipped": True, "reason": "not_configured"}

    safe_company = _scrub_sensitive_text(company_name or "", max_len=200)
    # Extra defense-in-depth strip of Indian Aadhaar/PAN tokens if passed in company field
    safe_company = re.sub(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)", "[REDACTED]", safe_company)
    safe_company = re.sub(r"(?<![A-Z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Z0-9])", "[REDACTED]", safe_company)

    dedup_key = f"inv:{investigation_id}:{status_value}:{overall_assessment}:{report_status}"
    if dedup_key in _RECENT_EVENTS:
        return {"ok": True, "duplicate": True, "investigation_id": investigation_id}

    payload = {
        "action": "record_investigation",
        "investigation_id": str(investigation_id).strip(),
        "user_id": str(user_id).strip(),
        "investigation_type": str(investigation_type).strip()[:48],
        "company_name": safe_company,
        "status": str(status_value).strip()[:32],
        "overall_assessment": str(overall_assessment).strip()[:16],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "report_status": str(report_status).strip()[:32],
    }

    result = await _post_to_apps_script(payload)
    if result.get("ok"):
        _mark_event_recorded(dedup_key)
    return result
