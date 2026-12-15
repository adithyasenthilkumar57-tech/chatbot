"""Permission-gated screen understanding via Gemini Multimodal."""

import asyncio
import base64
from io import BytesIO
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.context_manager import assemble_user_context
from app.ai.models_registry import resolve_chat_model
from app.ai.prompt_manager import build_system_instruction
from app.ai.provider_manager import classify_gemini_error
from app.ai.safety import sanitize_assistant_output
from app.ai.usage_tracker import log_model_usage
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import enforce_rate_limit
from app.database.session import get_db
from app.models.conversation import Conversation, Message
from app.models.governance import Permission
from app.models.user import User, UserSettings
from app.schemas.all import ScreenAnalyzeRequest
from app.services.audit import record_audit


router = APIRouter(prefix="/screen", tags=["screen"])


async def _ensure_screen_permission(db: AsyncSession, user_id: str) -> None:
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()
    perm = (
        await db.execute(
            select(Permission).where(
                Permission.user_id == user_id, Permission.scope == "screen"
            )
        )
    ).scalar_one_or_none()

    if not ((settings_row and settings_row.screen_permission_granted) or (perm and perm.granted)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Screen capture permission is disabled. Enable Screen Understanding explicitly first.",
        )


def _capture_desktop_png() -> tuple[str, int, int]:
    import mss
    from PIL import Image

    with mss.mss() as sct:
        monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
        shot = sct.grab(monitor)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        img.thumbnail((1600, 1000))
        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii"), img.width, img.height


@router.post("/capture-local")
async def capture_local_screen(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Capture the primary desktop monitor ONLY when user explicitly grants screen permission."""
    await _ensure_screen_permission(db, user.id)
    try:
        encoded, width, height = await asyncio.to_thread(_capture_desktop_png)
        await record_audit(
            db,
            user_id=user.id,
            event_type="screen_captured_local",
            resource_type="screen",
            details={"width": width, "height": height},
        )
        await db.commit()
        return {"mime_type": "image/png", "image_base64": encoded, "width": width, "height": height}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local host screen capture unavailable ({type(exc).__name__}). Use browser screen sharing instead.",
        )


@router.post("/analyze")
async def analyze_screen_capture(
    payload: ScreenAnalyzeRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="vision_analyze",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    await _ensure_screen_permission(db, user.id)
    key_info = await resolve_user_gemini_key(db, user.id)
    if not key_info.api_key:
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail="Screen understanding requires ECHO's central Gemini provider. Ask an administrator to configure a valid backend GEMINI_API_KEY.",
        )

    import base64
    from datetime import datetime, timezone

    try:
        base64.b64decode(payload.image_base64, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 image payload.",
        ) from exc

    conv = None
    if payload.conversation_id:
        conv = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == payload.conversation_id,
                    Conversation.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target conversation not found.",
            )

    start = time.perf_counter()
    ctx = await assemble_user_context(db, user=user, query=payload.prompt)
    try:
        model_name = resolve_chat_model(None, ctx.get("preferred_model"), strict=True)
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        ) from val_err
    system_instruction = build_system_instruction(
        character_name=ctx["character_name"],
        personality_preset=ctx["personality_preset"],
        custom_personality_prompt=ctx["custom_personality_prompt"],
        interaction_style=ctx["interaction_style"],
        operation_mode=ctx["operation_mode"],
        user_display_name=ctx["display_name"],
        language=ctx["language"],
        context_block=ctx["context_block"],
    )

    service = GeminiClientService(key_info.api_key)
    try:
        used_model = model_name
        raw_text, usage = await service.generate_multimodal_image_analysis(
            model=used_model,
            image_base64=payload.image_base64,
            mime_type=payload.mime_type,
            prompt=payload.prompt,
            system_instruction=system_instruction,
        )
        explanation = sanitize_assistant_output(raw_text)
        latency = int((time.perf_counter() - start) * 1000)
        await log_model_usage(
            db,
            user_id=user.id,
            conversation_id=payload.conversation_id,
            model_name=used_model,
            feature="vision",
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            total_tokens=usage["total_tokens"],
            latency_ms=latency,
        )
        await record_audit(
            db,
            user_id=user.id,
            event_type="screen_analyzed",
            resource_type="screen",
            details={"source": payload.capture_source, "model": used_model},
        )

        if conv is not None:
            db.add(
                Message(
                    conversation_id=conv.id,
                    user_id=user.id,
                    role="user",
                    content=f"[Screen Snapshot Attached] {payload.prompt}",
                    metadata_json={"screen_capture": True},
                )
            )
            db.add(
                Message(
                    conversation_id=conv.id,
                    user_id=user.id,
                    role="assistant",
                    content=explanation,
                    model_used=used_model,
                    animation_state="SPEAKING",
                    token_count=usage["total_tokens"],
                )
            )
            conv.last_message_at = datetime.now(timezone.utc)
        await db.commit()
        return {
            "explanation": explanation,
            "model": used_model,
            "latency_ms": latency,
            "animation_state": "SPEAKING",
        }
    except APIError as api_err:
        cat, msg = classify_gemini_error(api_err, model_id=model_name)
        http_map = {
            "auth_error": status.HTTP_401_UNAUTHORIZED,
            "model_unavailable": status.HTTP_404_NOT_FOUND,
            "quota_exhausted": status.HTTP_429_TOO_MANY_REQUESTS,
            "transient": status.HTTP_503_SERVICE_UNAVAILABLE,
        }
        raise HTTPException(
            status_code=http_map.get(cat, status.HTTP_502_BAD_GATEWAY),
            detail=msg,
        ) from api_err
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini vision analysis failed: {type(exc).__name__}",
        )
