"""Voice endpoints: Live bidirectional WebSocket, TTS synthesis, and STT transcription."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, WebSocket, status
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import enforce_rate_limit
from app.core.security import decode_access_token
from app.database.session import AsyncSessionLocal, get_db
from app.models.character import CharacterPreference
from app.models.user import User
from app.schemas.all import TTSRequest
from app.voice.live_gateway import run_live_voice_session
from app.voice.stt_service import transcribe_audio_bytes
from app.voice.tts_service import AVAILABLE_VOICES, synthesize_speech


router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/voices")
async def list_voices():
    return {"voices": AVAILABLE_VOICES}


@router.post("/tts")
async def text_to_speech(
    payload: TTSRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="voice_tts",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    voice_name = payload.voice_name
    if not voice_name:
        pref = (
            await db.execute(
                select(CharacterPreference)
                .where(
                    CharacterPreference.user_id == user.id,
                    CharacterPreference.is_active.is_(True),
                )
                .order_by(CharacterPreference.updated_at.desc())
                .limit(1)
            )
        ).scalars().first()
        voice_name = pref.voice_name if pref else "Fenrir"

    return await synthesize_speech(
        db,
        user_id=user.id,
        text=payload.text,
        voice_name=voice_name,
        speed=payload.speed,
    )


@router.post("/stt")
async def speech_to_text(
    request: Request,
    audio: UploadFile = File(...),
    language: str = Form("en-US"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await enforce_rate_limit(
        request,
        scope="voice_stt",
        limit=get_settings().echo_ai_rate_limit_per_minute,
        user_id=user.id,
    )
    raw = await audio.read()
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Audio clip exceeds 12MB limit.",
        )
    return await transcribe_audio_bytes(
        db,
        user_id=user.id,
        audio_bytes=raw,
        mime_type=audio.content_type or "audio/webm",
        language=language,
    )


@router.websocket("/ws/live")
async def live_voice_ws(
    websocket: WebSocket,
    token: str = Query(...),
):
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=4401)
            return
    except (jwt.PyJWTError, ValueError):
        await websocket.close(code=4401)
        return

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None and payload.get("supabase_user_id"):
            user = (
                await db.execute(
                    select(User).where(
                        User.supabase_user_id == str(payload["supabase_user_id"]).strip()
                    )
                )
            ).scalars().first()
        if user is None or not user.is_active:
            await websocket.close(code=4401)
            return
        await run_live_voice_session(websocket, db, user)
