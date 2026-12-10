"""Intelligent AI Provider Manager routing across Google Gemini, Groq Cloud, and Local Ollama."""

from dataclasses import dataclass
from typing import Any
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.groq_client import GroqClientService, RECOMMENDED_GROQ_MODELS, resolve_user_groq_key
from app.ai.models_registry import get_supported_models
from app.ai.ollama_client import check_ollama_status
from app.core.config import get_settings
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
            return "auth_error", "Gemini API authentication failed. Verify GEMINI_API_KEY."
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
    Determine effective provider mode ('auto' | 'manual') and ordered provider priority list.
    Note: Only tries free hosted providers (Gemini, Groq) and free local providers (Ollama / local_llm).
    """
    app_cfg = get_settings()

    if requested_provider and requested_provider in {"gemini", "groq", "ollama", "local_llm", "custom_finetuned"}:
        return "manual", [requested_provider]

    mode = (settings_row.provider_mode if settings_row else app_cfg.ai_provider_mode) or "auto"
    primary = (settings_row.ai_provider if settings_row else app_cfg.ai_primary_provider) or "gemini"
    fallback = (settings_row.fallback_provider if settings_row else app_cfg.ai_fallback_provider) or "groq"
    auto_fb = settings_row.auto_fallback_enabled if settings_row is not None else True

    if mode == "manual" or not auto_fb or requested_provider == "manual":
        return "manual", [primary]

    configured_priority = (
        list(settings_row.provider_priority_json or [])
        if settings_row and isinstance(settings_row.provider_priority_json, list)
        else [primary, fallback, "ollama"]
    )
    ordered: list[str] = []
    for cand in [primary, fallback, *configured_priority, "gemini", "groq", "ollama"]:
        if cand and cand != "none" and cand not in ordered:
            ordered.append(cand)
    return "auto", ordered


async def get_ai_providers_status(db: AsyncSession, user_id: str) -> dict[str, Any]:
    """Return full, secret-safe health/configuration matrix for Gemini, Groq, Ollama, and Custom LLM."""
    cfg = get_settings()
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()

    gemini_key = await resolve_user_gemini_key(db, user_id)
    groq_key = await resolve_user_groq_key(db, user_id)
    ollama_url = (settings_row.ollama_base_url if settings_row else cfg.ollama_base_url) or "http://localhost:11434"
    ollama_status = await check_ollama_status(ollama_url)

    mode, priority = resolve_provider_chain(settings_row)
    gemini_models = [
        {"id": m.id, "label": m.label, "tier": m.tier, "capabilities": list(m.capabilities), "recommended_for": m.recommended_for}
        for m in get_supported_models()
        if "text" in m.capabilities
    ]

    groq_live_models: list[dict[str, Any]] = []
    groq_test: dict[str, Any] = {"connected": False, "error": "GROQ_API_KEY not configured"}
    if groq_key.api_key:
        try:
            live = await GroqClientService(groq_key.api_key).list_live_models()
            groq_live_models = live
            groq_test = {"connected": True, "model_count": len(live)}
        except Exception as exc:
            groq_test = {"connected": False, "error": str(exc)}

    return {
        "provider_mode": mode,
        "primary_provider": settings_row.ai_provider if settings_row else cfg.ai_primary_provider,
        "fallback_provider": settings_row.fallback_provider if settings_row else cfg.ai_fallback_provider,
        "auto_fallback_enabled": settings_row.auto_fallback_enabled if settings_row else True,
        "provider_priority": priority,
        "free_tier_notice": (
            "Free API tiers are subject to provider rate limits and daily quotas. "
            "ECHO never enables paid billing or auto-upgrades to paid usage."
        ),
        "providers": {
            "gemini": {
                "id": "gemini",
                "label": "Google Gemini API",
                "configured": bool(gemini_key.api_key),
                "key_source": gemini_key.source,
                "key_hint": gemini_key.hint,
                "selected_model": (settings_row.preferred_model if settings_row else None) or cfg.gemini_model,
                "models": gemini_models,
            },
            "groq": {
                "id": "groq",
                "label": "Groq Cloud API",
                "configured": bool(groq_key.api_key),
                "key_source": groq_key.source,
                "key_hint": groq_key.hint,
                "selected_model": (settings_row.preferred_groq_model if settings_row else None) or cfg.groq_model,
                "connected": groq_test.get("connected", False),
                "last_error": groq_test.get("error") if not groq_test.get("connected") else None,
                "models": groq_live_models if groq_live_models else RECOMMENDED_GROQ_MODELS,
            },
            "ollama": {
                "id": "ollama",
                "label": "Local Ollama (Offline / Free)",
                "configured": bool(ollama_status.get("models")),
                "connected": ollama_status["connected"],
                "base_url": ollama_status["base_url"],
                "selected_model": (settings_row.ollama_model if settings_row else None) or (ollama_status["models"][0] if ollama_status["models"] else None),
                "models": [{"id": m, "label": m} for m in ollama_status.get("models", [])],
                "last_error": ollama_status.get("error"),
            },
        },
    }
