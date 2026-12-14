"""Gemini Speech-to-Text fallback service using gemini-3.5-transcribe / multimodal audio."""

import time
from google.genai import types
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.usage_tracker import log_model_usage
from app.core.config import get_settings


async def transcribe_audio_bytes(
    db: AsyncSession,
    *,
    user_id: str,
    audio_bytes: bytes,
    mime_type: str = "audio/webm",
    language: str = "en-US",
) -> dict:
    key_info = await resolve_user_gemini_key(db, user_id)
    if not key_info.api_key:
        return {
            "mode": "unavailable",
            "text": "",
            "error": "Central backend GEMINI_API_KEY is not configured; browser Web Speech API can be used locally.",
        }

    settings = get_settings()
    model = settings.gemini_stt_model
    start = time.perf_counter()
    service = GeminiClientService(key_info.api_key)

    try:
        parts = [
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            types.Part.from_text(
                text=f"Transcribe this spoken audio accurately in {language}. Return only the transcript text."
            ),
        ]
        response = await service.client.aio.models.generate_content(
            model=model,
            contents=parts,
            config=types.GenerateContentConfig(temperature=0.0),
        )
        transcript = (response.text or "").strip()
        latency = int((time.perf_counter() - start) * 1000)
        await log_model_usage(
            db,
            user_id=user_id,
            conversation_id=None,
            model_name=model,
            feature="stt",
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            latency_ms=latency,
        )
        return {"mode": "gemini_stt", "model": model, "text": transcript}
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        await log_model_usage(
            db,
            user_id=user_id,
            conversation_id=None,
            model_name=model,
            feature="stt",
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            latency_ms=latency,
            status="error",
            error_code=type(exc).__name__,
        )
        return {"mode": "error", "text": "", "error": f"{type(exc).__name__}: {exc}"}
