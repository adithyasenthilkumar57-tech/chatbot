"""Intelligent AI Provider Manager routing across Google Gemini, Groq Cloud, and Local Ollama."""

from dataclasses import dataclass
from typing import Any
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.groq_client import GroqClientService, merge_groq_catalog, resolve_user_groq_key
from app.ai.models_registry import get_supported_models
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.models.user import UserSettings


@dataclass
class ProviderAttemptError:
    provider: str
    category: str  # "missing_key" | "auth_error" | "quota_exhausted" | "model_unavailable" | "transient" | "invalid_request" | "offline"
    message: str


def classify_gemini_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, APIError):
        code = getattr(exc, "code", None)
        if code in {401, 403}:
            return (
                "auth_error",
                "Central Gemini API authentication failed. Please ask an administrator to verify the backend GEMINI_API_KEY.",
            )
        if code == 429:
            return "quota_exhausted", "Gemini free-tier rate limit or quota exceeded (HTTP 429)."
        if code == 404:
            return "model_unavailable", f"Selected Gemini model unavailable (HTTP 404)."
        if code in {500, 502, 503, 504}:
            return "transient", f"Gemini service temporarily unavailable (HTTP {code})."
        return "invalid_request", f"Gemini rejected request (HTTP {code}): {type(exc).__name__}"
    if isinstance(exc, TimeoutError):
        return "transient", "Gemini request timed out."
    return "transient", f"Gemini connection error ({type(exc).__name__})."


def resolve_provider_chain(
    settings_row: UserSettings | None,
    *,
    requested_provider: str | None = None,
) -> tuple[str, list[str]]:
    """
    Resolve the user's strict manual AI provider selection without automatic cross-provider switching.
    Supports Groq and Google Gemini (plus internal local_llm adapter when explicitly selected).
    """
    app_cfg = get_settings()

    if requested_provider and requested_provider in {"groq", "gemini", "local_llm", "custom_finetuned"}:
        return "manual", [requested_provider]

    primary = (settings_row.ai_provider if settings_row else app_cfg.ai_primary_provider) or "groq"
    if primary not in {"groq", "gemini", "local_llm", "custom_finetuned"}:
        primary = "groq"
    return "manual", [primary]


async def get_ai_providers_status(
    db: AsyncSession,
    user_id: str,
    *,
    is_admin: bool = False,
) -> dict[str, Any]:
    """Return full, secret-safe health/configuration matrix for Gemini, Groq, Ollama, and Custom LLM."""
    cfg = get_settings()
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()

    gemini_key = await resolve_user_gemini_key(db, user_id)
    groq_key = await resolve_user_groq_key(db, user_id)
    shared_gemini = bool(cfg.active_gemini_api_key)
    shared_groq = bool(cfg.active_groq_api_key)
    shared_available = shared_gemini or shared_groq

    mode, priority = resolve_provider_chain(settings_row)
    curated_gemini_models = [
        {"id": m.id, "label": m.label, "tier": m.tier, "capabilities": list(m.capabilities), "recommended_for": m.recommended_for}
        for m in get_supported_models()
        if "text" in m.capabilities
    ]
    gemini_models = list(curated_gemini_models)
    gemini_test: dict[str, Any] = {"connected": False, "error": "GEMINI_API_KEY not configured"}
    if gemini_key.api_key:
        try:
            live_gem = await GeminiClientService(gemini_key.api_key).list_live_chat_models()
            gemini_test = {"connected": True, "model_count": len(live_gem)}
            if live_gem:
                curated_by_id = {m["id"]: m for m in curated_gemini_models}
                merged_gem: list[dict[str, Any]] = []
                seen_gem: set[str] = set()
                for m in live_gem:
                    mid = m["id"]
                    seen_gem.add(mid)
                    base = curated_by_id.get(mid)
                    merged_gem.append({**(base or m), "verified_live": True})
                for m in curated_gemini_models:
                    if m["id"] not in seen_gem:
                        merged_gem.append(m)
                gemini_models = merged_gem
        except Exception as exc:
            gemini_test = {"connected": False, "error": redact_secrets(str(exc)) or type(exc).__name__}

    groq_live_models: list[dict[str, Any]] = []
    groq_test: dict[str, Any] = {"connected": False, "error": "GROQ_API_KEY not configured"}
    if groq_key.api_key:
        try:
            live = await GroqClientService(groq_key.api_key).list_live_models()
            groq_live_models = live
            groq_test = {"connected": True, "model_count": len(live)}
        except Exception as exc:
            groq_test = {"connected": False, "error": redact_secrets(str(exc)) or type(exc).__name__}
    groq_models = merge_groq_catalog(groq_live_models)

    return {
        "provider_mode": "manual",
        "primary_provider": priority[0],
        "fallback_provider": "none",
        "auto_fallback_enabled": False,
        "provider_priority": ["groq", "gemini"],
        "supported_providers": ["groq", "gemini"],
        "shared_ai_available": shared_available,
        "shared_primary_provider": "groq" if shared_groq else ("gemini" if shared_gemini else None),
        "default_provider": priority[0],
        "shared_gemini_configured": shared_gemini,
        "shared_groq_configured": shared_groq,
        "is_admin": is_admin,
        "admin_notice": (
            None
            if (shared_available or bool(gemini_key.api_key) or bool(groq_key.api_key))
            else "ECHO's central AI service is not configured yet. Ask an administrator to configure a valid backend GROQ_API_KEY and/or GEMINI_API_KEY."
        ),
        "free_tier_notice": (
            "ECHO uses centralized backend keys for Groq and Google Gemini so every user can select their preferred provider and model directly without personal API keys."
        ),
        "providers": {
            "groq": {
                "id": "groq",
                "label": "Groq Cloud API",
                "configured": bool(groq_key.api_key),
                "key_source": groq_key.source,
                "key_hint": groq_key.hint if groq_key.source == "user" else None,
                "selected_model": (settings_row.preferred_groq_model if settings_row else None) or cfg.groq_model,
                "connected": groq_test.get("connected", False),
                "last_error": groq_test.get("error") if not groq_test.get("connected") else None,
                "models": groq_models,
            },
            "gemini": {
                "id": "gemini",
                "label": "Google Gemini API",
                "configured": bool(gemini_key.api_key),
                "key_source": gemini_key.source,
                "key_hint": gemini_key.hint if gemini_key.source == "user" else None,
                "selected_model": (settings_row.preferred_model if settings_row else None) or cfg.gemini_model,
                "connected": gemini_test.get("connected", False),
                "last_error": gemini_test.get("error") if not gemini_test.get("connected") else None,
                "models": gemini_models,
            },
        },
    }
