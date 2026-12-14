"""Gemini TTS service with graceful fallback signaling for client Web Speech synthesis."""

import base64
import time
from sqlalchemy.ext.asyncio import AsyncSession

from google.genai import types
from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.usage_tracker import log_model_usage
from app.core.config import get_settings


AVAILABLE_VOICES = [
    {"id": "Fenrir", "label": "Fenrir — Confident & expressive (ECHO Default)", "recommended_for": "Official ECHO Companion"},
    {"id": "Puck", "label": "Puck — Warm & playful conversationalist", "recommended_for": "Casual / Friendly Companion"},
    {"id": "Charon", "label": "Charon — Calm, deep & analytical", "recommended_for": "Developer / System Mode"},
    {"id": "Kore", "label": "Kore — Clear & balanced", "recommended_for": "Study / Research"},
    {"id": "Aoede", "label": "Aoede — Smooth & articulate", "recommended_for": "Creative Brainstorming"},
]


async def synthesize_speech(
    db: AsyncSession,
    *,
    user_id: str,
    text: str,
    voice_name: str = "Fenrir",
    speed: float = 1.0,
) -> dict:
    """Synthesize speech via Gemini TTS when API key is connected, else return fallback metadata."""
    key_info = await resolve_user_gemini_key(db, user_id)
    if not key_info.api_key:
        return {
            "mode": "browser_fallback",
            "reason": "Central backend GEMINI_API_KEY not configured",
            "voice_name": voice_name,
            "speed": speed,
            "text": text,
        }

    settings = get_settings()
    model = settings.gemini_tts_model
    start = time.perf_counter()
    service = GeminiClientService(key_info.api_key)

    try:
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        )
        prompt = text if speed == 1.0 else f"[Speak at {speed:.2f}x natural pace] {text}"
        resp = await service.live_client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )
        candidates = getattr(resp, "candidates", None) or []
        for cand in candidates:
            parts = getattr(cand.content, "parts", None) or []
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    audio_b64 = base64.b64encode(inline.data).decode("ascii")
                    latency = int((time.perf_counter() - start) * 1000)
                    await log_model_usage(
                        db,
                        user_id=user_id,
                        conversation_id=None,
                        model_name=model,
                        feature="tts",
                        input_tokens=0,
                        output_tokens=0,
                        total_tokens=0,
                        latency_ms=latency,
                    )
                    return {
                        "mode": "gemini_tts",
                        "model": model,
                        "mime_type": inline.mime_type or "audio/wav",
                        "audio_base64": audio_b64,
                        "voice_name": voice_name,
                        "speed": speed,
                    }
        return {
            "mode": "browser_fallback",
            "reason": "No audio bytes returned by TTS model",
            "voice_name": voice_name,
            "speed": speed,
            "text": text,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        await log_model_usage(
            db,
            user_id=user_id,
            conversation_id=None,
            model_name=model,
            feature="tts",
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            latency_ms=latency,
            status="error",
            error_code=type(exc).__name__,
        )
        return {
            "mode": "browser_fallback",
            "reason": f"Gemini TTS fallback ({type(exc).__name__})",
            "voice_name": voice_name,
            "speed": speed,
            "text": text,
        }
