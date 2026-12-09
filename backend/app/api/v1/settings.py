"""User profile, settings, Gemini API key vault, and model catalog routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.models_registry import get_supported_models
from app.ai.modes import ECHO_MODES
from app.ai.providers import check_openai_compatible_health
from app.api.deps import get_current_user
from app.core.security import encrypt_secret, mask_api_key
from app.database.session import get_db
from app.models.governance import Integration
from app.models.user import User, UserProfile, UserSettings
from app.schemas.all import (
    GeminiKeyUpdateRequest,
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


def _serialize_settings(row: UserSettings, key_info) -> UserSettingsOut:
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
        gemini_key_hint=key_info.hint,
        gemini_key_source=key_info.source,
        preferred_model=row.preferred_model,
        ai_provider=row.ai_provider,
        local_llm_base_url=row.local_llm_base_url,
        local_llm_model=row.local_llm_model,
        echo_mode=row.echo_mode,
        camera_privacy_locked=row.camera_privacy_locked,
    )


@router.get("/settings", response_model=UserSettingsOut)
async def get_settings_route(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    key_info = await resolve_user_gemini_key(db, user.id)
    return _serialize_settings(row, key_info)


@router.patch("/settings", response_model=UserSettingsOut)
async def update_settings_route(
    payload: UserSettingsUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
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
    return _serialize_settings(row, key_info)


@router.post("/settings/test-local-llm")
async def test_local_llm_endpoint(
    payload: LocalLlmTestRequest,
    _user: User = Depends(get_current_user),
):
    return await check_openai_compatible_health(payload.base_url)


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


@router.get("/models")
async def list_models(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    key_info = await resolve_user_gemini_key(db, user.id)
    live_models: list[str] = []
    live_error: str | None = None
    if key_info.api_key:
        try:
            res = await GeminiClientService(key_info.api_key).validate_connection()
            live_models = res.get("available_models_sample", [])
        except Exception as exc:
            live_error = f"{type(exc).__name__}"

    return {
        "gemini_key_configured": bool(key_info.api_key),
        "key_source": key_info.source,
        "key_hint": key_info.hint,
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
