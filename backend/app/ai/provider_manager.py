"""Intelligent AI Provider Manager routing across Google Gemini, Groq Cloud, and Local Ollama."""

from dataclasses import dataclass
from typing import Any
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import (
    GeminiClientService,
    extract_gemini_error_info,
    is_gemini_timeout_or_network_error,
    resolve_user_gemini_key,
)
from app.ai.groq_client import GroqClientService, merge_groq_catalog, resolve_user_groq_key
from app.ai.models_registry import (
    DEPRECATED_GEMINI_MODELS,
    DEPRECATED_GROQ_MODELS,
    get_supported_models,
    is_non_chat_model,
)
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.models.user import UserSettings


@dataclass
class ProviderAttemptError:
    provider: str
    category: str  # "missing_key" | "auth_error" | "quota_exhausted" | "model_unavailable" | "transient" | "invalid_request" | "offline"
    message: str


def classify_gemini_error(exc: Exception, *, model_id: str | None = None) -> tuple[str, str]:
    """Classify Gemini API exceptions using HTTP status, canonical API status, and redacted message."""
    model_label = f" ({model_id})" if model_id else ""
    if isinstance(exc, APIError):
        code, status_str, msg = extract_gemini_error_info(exc)
        low = msg.lower()
        if code in {401, 403} or status_str in {"UNAUTHENTICATED", "PERMISSION_DENIED"} or (
            code == 400 and ("api key" in low or "api_key_invalid" in low or "permission" in low)
        ):
            return (
                "auth_error",
                "Central Gemini API authentication failed. Please ask an administrator to verify the backend GEMINI_API_KEY.",
            )
        if code == 404 or status_str == "NOT_FOUND" or (
            ("model" in low or "models/" in low)
            and any(tok in low for tok in ("not found", "no longer available", "not supported", "deprecated"))
        ):
            return (
                "model_unavailable",
                f"Selected Gemini model{model_label} is unavailable or deprecated (HTTP {code or 404}). Choose an active model such as gemini-3.5-flash-lite or switch manually to Groq.",
            )
        if code == 429 or status_str == "RESOURCE_EXHAUSTED" or "quota" in low or "rate limit" in low:
            return (
                "quota_exhausted",
                f"Gemini usage quota or rate limit exceeded{model_label} (HTTP 429). Check your Google AI Studio plan/limits, or choose another model / switch manually to Groq.",
            )
        if code == 503 or status_str == "UNAVAILABLE" or any(
            tok in low for tok in ("high demand", "temporarily unavailable", "overloaded")
        ):
            return (
                "transient",
                f"Gemini service for{model_label or ' the selected model'} is temporarily unavailable due to high demand (HTTP 503) after limited retries. Please retry shortly or select another model / switch to Groq.",
            )
        if code in {500, 502, 504} or status_str in {"INTERNAL", "DEADLINE_EXCEEDED"}:
            return (
                "transient",
                f"Gemini service timed out or hit a temporary server error (HTTP {code or status_str}). Retry shortly or manually choose another model.",
            )
        return "invalid_request", f"Gemini rejected request (HTTP {code}): {msg[:180] or type(exc).__name__}"
    if is_gemini_timeout_or_network_error(exc):
        return "transient", f"Gemini request{model_label} timed out or lost connection ({type(exc).__name__}). Try again or pick a faster model like gemini-3.5-flash-lite."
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
        if "text" in m.capabilities and m.id.lower() not in DEPRECATED_GEMINI_MODELS
    ]
    default_gemini_fallback = next(
        (m for m in curated_gemini_models if m["id"] == "gemini-3.5-flash-lite"),
        {
            "id": "gemini-3.5-flash-lite",
            "label": "Gemini 3.5 Flash-Lite",
            "tier": "fast",
            "capabilities": ["text", "vision", "audio", "pdf", "tools", "streaming"],
            "recommended_for": "Low-latency live-verified default Gemini chat model",
        },
    )
    # Without a live provider catalog, only expose the live-verified initial default model.
    gemini_models = [{**default_gemini_fallback, "verified_live": False}]
    gemini_test: dict[str, Any] = {"connected": False, "error": "GEMINI_API_KEY not configured"}
    if gemini_key.api_key:
        try:
            live_gem = await GeminiClientService(gemini_key.api_key).list_live_chat_models()
            gemini_test = {"connected": True, "model_count": len(live_gem)}
            if live_gem:
                live_by_id = {
                    m["id"]: m
                    for m in live_gem
                    if not is_non_chat_model(m["id"]) and m["id"].lower() not in DEPRECATED_GEMINI_MODELS
                }
                # Put verified default + curated Gemini 4 models first when present in live catalog, then all remaining live models
                curated_by_id = {b["id"]: b for b in curated_gemini_models}
                priority_order = [
                    "gemini-3.5-flash-lite",
                    "gemini-4-hydrogen",
                    "gemini-4-carbon",
                    "gemini-4-neon",
                ]
                merged_gem: list[dict[str, Any]] = []
                seen_gem: set[str] = set()
                for pid in priority_order:
                    if pid in live_by_id:
                        base = curated_by_id.get(pid) or live_by_id[pid]
                        merged_gem.append({**base, "verified_live": True})
                        seen_gem.add(pid)
                for mid in sorted(live_by_id):
                    if mid not in seen_gem:
                        base = curated_by_id.get(mid)
                        merged_gem.append({**(base or live_by_id[mid]), "verified_live": True})
                        seen_gem.add(mid)
                if merged_gem:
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

    groq_ids = {m["id"] for m in groq_models}
    raw_saved_groq = (settings_row.preferred_groq_model if settings_row else None) or ""
    default_groq = (cfg.groq_model or "").strip()
    if default_groq.lower() in DEPRECATED_GROQ_MODELS or default_groq not in groq_ids:
        default_groq = groq_models[0]["id"] if groq_models else "openai/gpt-oss-120b"
    selected_groq_model = (
        raw_saved_groq.strip()
        if raw_saved_groq.strip()
        and raw_saved_groq.strip().lower() not in DEPRECATED_GROQ_MODELS
        and raw_saved_groq.strip() in groq_ids
        else default_groq
    )

    gem_ids = {m["id"] for m in gemini_models}
    raw_saved_gem = (settings_row.preferred_model if settings_row else None) or ""
    default_gem = (cfg.gemini_model or "").strip()
    if default_gem.lower() in DEPRECATED_GEMINI_MODELS or default_gem not in gem_ids:
        default_gem = gemini_models[0]["id"] if gemini_models else "gemini-3.5-flash-lite"
    selected_gem_model = (
        raw_saved_gem.strip()
        if raw_saved_gem.strip()
        and raw_saved_gem.strip().lower() not in DEPRECATED_GEMINI_MODELS
        and raw_saved_gem.strip() in gem_ids
        else default_gem
    )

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
        "pricing_notice": (
            "ECHO routes requests via centralized backend Groq and Google Gemini API keys. "
            "Model availability, rate limits, and usage billing follow each provider's current pricing and active plan terms."
        ),
        "free_tier_notice": (
            "ECHO routes requests via centralized backend Groq and Google Gemini API keys. "
            "Model availability, rate limits, and usage billing follow each provider's current pricing and active plan terms."
        ),
        "providers": {
            "groq": {
                "id": "groq",
                "label": "Groq Cloud API",
                "configured": bool(groq_key.api_key),
                "key_source": groq_key.source,
                "key_hint": groq_key.hint if groq_key.source == "user" else None,
                "selected_model": selected_groq_model,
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
                "selected_model": selected_gem_model,
                "connected": gemini_test.get("connected", False),
                "last_error": gemini_test.get("error") if not gemini_test.get("connected") else None,
                "models": gemini_models,
            },
        },
    }
