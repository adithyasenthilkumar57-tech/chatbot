"""User profile, settings, Gemini API key vault, and model catalog routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from urllib.parse import urlparse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.groq_client import GroqClientService, resolve_user_groq_key
from app.ai.models_registry import (
    DEPRECATED_GEMINI_MODELS,
    get_supported_models,
    is_non_chat_model,
    validate_provider_model_id,
)
from app.ai.modes import ECHO_MODES
from app.ai.ollama_client import check_ollama_status
from app.ai.provider_manager import get_ai_providers_status
from app.ai.providers import check_openai_compatible_health
from app.api.deps import get_current_user, is_user_admin, require_admin_user
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.core.security import encrypt_secret, mask_api_key
from app.database.session import get_db
from app.models.governance import Integration
from app.models.user import User, UserProfile, UserSettings
from app.schemas.all import (
    AiConnectionTestRequest,
    GeminiKeyUpdateRequest,
    GroqKeyUpdateRequest,
    LocalLlmTestRequest,
    UserProfileOut,
    UserProfileUpdate,
    UserSettingsOut,
    UserSettingsUpdate,
)
from app.services.audit import record_audit


router = APIRouter(tags=["settings"])


@router.get("/profile", response_model=UserProfileOut)
async def get_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    profile = (await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))).scalar_one()
    return UserProfileOut.model_validate(profile)


@router.patch("/profile", response_model=UserProfileOut)
async def update_profile(
    payload: UserProfileUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = (await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))).scalar_one()
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(profile, field, val)
    await db.commit()
    await db.refresh(profile)
    return UserProfileOut.model_validate(profile)


def serialize_user_settings(row: UserSettings, key_info, groq_info) -> UserSettingsOut:
    cfg = get_settings()
    shared_gemini = bool(cfg.active_gemini_api_key)
    shared_groq = bool(cfg.active_groq_api_key)
    shared_available = shared_gemini or shared_groq
    priority = row.provider_priority_json if isinstance(row.provider_priority_json, list) else ["groq", "gemini"]
    return UserSettingsOut(
        theme=row.theme,
        companion_enabled=row.companion_enabled,
        companion_always_on_top=row.companion_always_on_top,
        companion_size=row.companion_size,
        companion_position_json=row.companion_position_json,
        global_shortcut=row.global_shortcut,
        startup_launch=row.startup_launch,
        pause_companion=row.pause_companion,
        voice_wake_word_enabled=row.voice_wake_word_enabled,
        voice_language=row.voice_language,
        voice_speed=row.voice_speed,
        mic_permission_granted=row.mic_permission_granted,
        screen_permission_granted=row.screen_permission_granted,
        operation_mode=row.operation_mode,
        memory_paused=row.memory_paused,
        gemini_key_configured=bool(key_info.api_key),
        gemini_key_hint=key_info.hint if key_info.source == "user" else None,
        gemini_key_source=key_info.source,
        shared_ai_available=shared_available,
        shared_gemini_configured=shared_gemini,
        shared_groq_configured=shared_groq,
        ai_access_ready=bool(key_info.api_key or groq_info.api_key),
        preferred_model=row.preferred_model,
        ai_provider=row.ai_provider,
        provider_mode=row.provider_mode,
        fallback_provider=row.fallback_provider,
        provider_priority_json=priority,
        groq_key_configured=bool(groq_info.api_key),
        groq_key_hint=groq_info.hint if groq_info.source == "user" else None,
        groq_key_source=groq_info.source,
        preferred_groq_model=row.preferred_groq_model,
        ollama_base_url=row.ollama_base_url,
        ollama_model=row.ollama_model,
        auto_fallback_enabled=row.auto_fallback_enabled,
        local_llm_base_url=row.local_llm_base_url,
        local_llm_model=row.local_llm_model,
        echo_mode=row.echo_mode,
        camera_privacy_locked=row.camera_privacy_locked,
    )


@router.get("/settings", response_model=UserSettingsOut)
async def get_settings_route(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    key_info = await resolve_user_gemini_key(db, user.id)
    groq_info = await resolve_user_groq_key(db, user.id)
    return serialize_user_settings(row, key_info, groq_info)


@router.patch("/settings", response_model=UserSettingsOut)
async def update_settings_route(
    payload: UserSettingsUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.preferred_model is not None and payload.preferred_model.strip():
        ok_gem, err_gem = validate_provider_model_id("gemini", payload.preferred_model)
        if not ok_gem:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_gem)
    if payload.preferred_groq_model is not None and payload.preferred_groq_model.strip():
        ok_groq, err_groq = validate_provider_model_id("groq", payload.preferred_groq_model)
        if not ok_groq:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_groq)

    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    updates = payload.model_dump(exclude_none=True)
    for field, val in updates.items():
        setattr(row, field, val)
    if updates:
        await record_audit(
            db,
            user_id=user.id,
            event_type="settings_updated",
            resource_type="user_settings",
            resource_id=row.id,
            details={"fields": list(updates.keys())},
        )
    await db.commit()
    await db.refresh(row)
    key_info = await resolve_user_gemini_key(db, user.id)
    groq_info = await resolve_user_groq_key(db, user.id)
    return serialize_user_settings(row, key_info, groq_info)


def _validate_provider_base_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provider URL must use http:// or https://.")
    host = parsed.hostname.strip().lower()
    if host in {"169.254.169.254", "metadata.google.internal"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cloud metadata endpoints are blocked.")
    return url.strip()


@router.post("/settings/test-local-llm")
async def test_local_llm_endpoint(
    payload: LocalLlmTestRequest,
    _user: User = Depends(get_current_user),
):
    safe_url = _validate_provider_base_url(payload.base_url)
    return await check_openai_compatible_health(safe_url)


@router.get("/settings/modes")
async def list_echo_modes(_user: User = Depends(get_current_user)):
    return {
        "modes": [
            {
                "id": spec.id,
                "label": spec.label,
                "description": spec.description,
            }
            for spec in ECHO_MODES.values()
        ]
    }


@router.put("/settings/gemini-key")
async def save_gemini_key(
    payload: GeminiKeyUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw_key = payload.api_key.strip()
    if raw_key in {"your_key_here", "REPLACE_ME"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a real Gemini API key.",
        )

    validation = {"connected": False, "available_models_sample": []}
    if payload.validate_live:
        try:
            svc = GeminiClientService(raw_key)
            validation = await svc.validate_connection()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Gemini API key validation failed: {type(exc).__name__}",
            )

    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    row.encrypted_gemini_api_key = encrypt_secret(raw_key)
    row.gemini_key_hint = mask_api_key(raw_key)

    integ = (
        await db.execute(
            select(Integration).where(
                Integration.user_id == user.id, Integration.provider == "gemini"
            )
        )
    ).scalar_one_or_none()
    if integ:
        integ.status = "connected"

    await record_audit(
        db,
        user_id=user.id,
        event_type="gemini_key_updated",
        resource_type="user_settings",
        resource_id=row.id,
        details={"hint": row.gemini_key_hint, "validated_live": payload.validate_live},
    )
    await db.commit()
    return {
        "configured": True,
        "hint": row.gemini_key_hint,
        "validation": validation,
    }


@router.delete("/settings/gemini-key")
async def clear_gemini_key(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    row.encrypted_gemini_api_key = None
    row.gemini_key_hint = None
    await record_audit(
        db,
        user_id=user.id,
        event_type="gemini_key_removed",
        resource_type="user_settings",
        resource_id=row.id,
    )
    await db.commit()
    return {"configured": False}


@router.put("/settings/groq-key")
async def save_groq_key(
    payload: GroqKeyUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw_key = payload.api_key.strip()
    if raw_key in {"your_key_here", "YOUR_NEW_GROQ_API_KEY", "REPLACE_ME"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid Groq API key.",
        )

    validation = {"connected": False}
    if payload.validate_live:
        validation = await GroqClientService(raw_key).validate_connection()
        if not validation.get("connected"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Groq API validation failed: {validation.get('error', 'Unauthorized key')}",
            )

    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    row.encrypted_groq_api_key = encrypt_secret(raw_key)
    row.groq_key_hint = mask_api_key(raw_key)
    await record_audit(
        db,
        user_id=user.id,
        event_type="groq_key_updated",
        resource_type="user_settings",
        resource_id=row.id,
        details={"hint": row.groq_key_hint, "validated_live": payload.validate_live},
    )
    await db.commit()
    return {"configured": True, "hint": row.groq_key_hint, "validation": validation}


@router.delete("/settings/groq-key")
async def clear_groq_key(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    row.encrypted_groq_api_key = None
    row.groq_key_hint = None
    await record_audit(
        db,
        user_id=user.id,
        event_type="groq_key_removed",
        resource_type="user_settings",
        resource_id=row.id,
    )
    await db.commit()
    return {"configured": False}


@router.get("/ai/providers")
async def list_ai_providers(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_ai_providers_status(db, user.id, is_admin=is_user_admin(user))


@router.get("/ai/models")
async def list_all_ai_models(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_ai_providers_status(db, user.id, is_admin=is_user_admin(user))


@router.get("/settings/admin/providers")
async def get_admin_provider_overview(
    _admin: User = Depends(require_admin_user),
):
    """Administrator-only centralized AI provider status without revealing secret values."""
    cfg = get_settings()
    return {
        "shared_ai_available": bool(cfg.active_gemini_api_key or cfg.active_groq_api_key),
        "shared_gemini_configured": bool(cfg.active_gemini_api_key),
        "shared_groq_configured": bool(cfg.active_groq_api_key),
        "default_gemini_model": cfg.gemini_model,
        "default_groq_model": cfg.groq_model,
        "ai_provider_mode": cfg.ai_provider_mode,
        "ai_primary_provider": cfg.ai_primary_provider,
        "ai_fallback_provider": cfg.ai_fallback_provider,
        "ai_rate_limit_per_minute": cfg.echo_ai_rate_limit_per_minute,
        "admin_emails_configured": len(cfg.admin_emails_set),
    }


async def _probe_gemini_connection(key: str | None) -> dict:
    """Validate a Gemini API key and check default model availability without duplicating route logic."""
    if not key:
        return {
            "provider": "gemini",
            "connected": False,
            "error": "Central backend GEMINI_API_KEY is not configured.",
        }
    cfg = get_settings()
    try:
        svc = GeminiClientService(key)
        res = await svc.validate_connection()
        sample = res.get("available_models_sample") or []
        if cfg.gemini_model in sample:
            ok_def, def_err = True, None
        else:
            try:
                ok_def, def_err = await svc.verify_model_available(cfg.gemini_model)
            except Exception as model_exc:
                ok_def, def_err = False, redact_secrets(f"{type(model_exc).__name__}: {model_exc}")
        return {
            "provider": "gemini",
            **res,
            "default_model": cfg.gemini_model,
            "default_model_available": ok_def,
            "default_model_error": def_err,
        }
    except Exception as exc:
        return {
            "provider": "gemini",
            "connected": False,
            "error": redact_secrets(f"{type(exc).__name__}: {exc}"),
        }


async def _probe_groq_connection(key: str | None) -> dict:
    """Validate a Groq API key and report live model catalog availability safely."""
    if not key:
        return {
            "provider": "groq",
            "connected": False,
            "error": "Central backend GROQ_API_KEY is not configured.",
        }
    res = await GroqClientService(key).validate_connection()
    if isinstance(res, dict) and isinstance(res.get("error"), str):
        res["error"] = redact_secrets(res["error"])
    return {"provider": "groq", **res}


@router.post("/settings/admin/test-connection")
async def admin_test_provider_connection(
    payload: AiConnectionTestRequest,
    _admin: User = Depends(require_admin_user),
):
    """Administrator live connectivity test for centralized backend AI providers."""
    cfg = get_settings()
    if payload.provider == "gemini":
        key = payload.api_key.strip() if payload.api_key else cfg.active_gemini_api_key
        return await _probe_gemini_connection(key)

    if payload.provider == "groq":
        key = payload.api_key.strip() if payload.api_key else cfg.active_groq_api_key
        return await _probe_groq_connection(key)

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported central provider for administrator probe.",
    )


@router.post("/ai/test-connection")
async def test_ai_provider_connection(
    payload: AiConnectionTestRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.provider == "gemini":
        key_info = await resolve_user_gemini_key(db, user.id)
        if not payload.api_key and key_info.source == "environment" and not is_user_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access required to probe the central server provider.",
            )
        key = payload.api_key.strip() if payload.api_key else key_info.api_key
        return await _probe_gemini_connection(key)

    if payload.provider == "groq":
        groq_info = await resolve_user_groq_key(db, user.id)
        if not payload.api_key and groq_info.source == "environment" and not is_user_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access required to probe the central server provider.",
            )
        key = payload.api_key.strip() if payload.api_key else groq_info.api_key
        return await _probe_groq_connection(key)

    if payload.provider == "ollama":
        row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one_or_none()
        url = _validate_provider_base_url(
            payload.base_url or (row.ollama_base_url if row else None) or "http://localhost:11434"
        )
        res = await check_ollama_status(url)
        return {"provider": "ollama", **res}

    url = (payload.base_url or "").strip()
    if not url:
        return {"provider": "local_llm", "connected": False, "error": "Base URL is required."}
    safe_url = _validate_provider_base_url(url)
    res = await check_openai_compatible_health(safe_url)
    return {"provider": "local_llm", **res}


@router.get("/models")
async def list_models(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    key_info = await resolve_user_gemini_key(db, user.id)
    live_models: list[str] = []
    live_error: str | None = None
    if key_info.api_key:
        try:
            res = await GeminiClientService(key_info.api_key).validate_connection()
            live_models = [
                m
                for m in res.get("available_models_sample", [])
                if not is_non_chat_model(m) and m.lower() not in DEPRECATED_GEMINI_MODELS
            ]
        except Exception as exc:
            live_error = f"{type(exc).__name__}"

    return {
        "gemini_key_configured": bool(key_info.api_key),
        "key_source": key_info.source,
        "key_hint": key_info.hint if key_info.source == "user" else None,
        "shared_ai_available": bool(get_settings().active_gemini_api_key or get_settings().active_groq_api_key),
        "configured_models": [
            {
                "id": m.id,
                "label": m.label,
                "tier": m.tier,
                "capabilities": list(m.capabilities),
                "recommended_for": m.recommended_for,
            }
            for m in get_supported_models()
        ],
        "live_api_models_sample": live_models,
        "live_validation_error": live_error,
    }
