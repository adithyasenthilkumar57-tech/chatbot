"""Gemini Live API bidirectional WebSocket proxy supporting low-latency voice & interruption."""

import asyncio
import base64
import json
from fastapi import WebSocket, WebSocketDisconnect
from google.genai import types
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.context_manager import assemble_user_context
from app.ai.prompt_manager import build_system_instruction
from app.core.config import get_settings
from app.models.user import User


async def run_live_voice_session(
    websocket: WebSocket,
    db: AsyncSession,
    user: User,
) -> None:
    """Bridge client WebSocket audio/text frames with Gemini Live API (client.aio.live.connect)."""
    await websocket.accept()
    key_info = await resolve_user_gemini_key(db, user.id)
    if not key_info.api_key:
        await websocket.send_json(
            {
                "type": "status",
                "status": "fallback_required",
                "reason": "Central backend GEMINI_API_KEY is not configured. Switching to standard speech pipeline.",
            }
        )
        await websocket.close(code=1000)
        return

    settings = get_settings()
    ctx = await assemble_user_context(db, user=user, query="live voice conversation")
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

    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=system_instruction,
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=ctx["voice_name"]
                )
            )
        ),
    )

    service = GeminiClientService(key_info.api_key)
    try:
        async with service.live_client.aio.live.connect(
            model=settings.gemini_live_model, config=config
        ) as session:
            await websocket.send_json(
                {
                    "type": "status",
                    "status": "connected",
                    "model": settings.gemini_live_model,
                    "voice": ctx["voice_name"],
                }
            )

            async def _pump_client_to_gemini() -> None:
                while True:
                    raw = await websocket.receive_text()
                    try:
                        payload = json.loads(raw)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
                    if not isinstance(payload, dict):
                        continue
                    msg_type = payload.get("type")
                    if msg_type == "audio_chunk" and payload.get("data"):
                        try:
                            pcm_bytes = base64.b64decode(payload["data"])
                        except (ValueError, TypeError):
                            continue
                        await session.send_realtime_input(
                            audio=types.Blob(
                                data=pcm_bytes,
                                mime_type=payload.get("mime_type", "audio/pcm;rate=16000"),
                            )
                        )
                    elif msg_type == "text" and payload.get("text"):
                        await session.send_realtime_input(text=str(payload["text"]))
                    elif msg_type == "interrupt":
                        # Client signaled barge-in: pause playback locally and nudge turn state
                        await websocket.send_json({"type": "state", "animation_state": "LISTENING"})
                    elif msg_type == "close":
                        break

            async def _pump_gemini_to_client() -> None:
                async for response in session.receive():
                    sc = getattr(response, "server_content", None)
                    if sc is None:
                        continue
                    if getattr(sc, "interrupted", False):
                        await websocket.send_json({"type": "interrupted"})
                        await websocket.send_json({"type": "state", "animation_state": "LISTENING"})
                    model_turn = getattr(sc, "model_turn", None)
                    if model_turn and getattr(model_turn, "parts", None):
                        for part in model_turn.parts:
                            inline = getattr(part, "inline_data", None)
                            if inline and getattr(inline, "data", None):
                                await websocket.send_json(
                                    {
                                        "type": "audio_chunk",
                                        "mime_type": inline.mime_type or "audio/pcm;rate=24000",
                                        "data": base64.b64encode(inline.data).decode("ascii"),
                                    }
                                )
                            elif getattr(part, "text", None):
                                await websocket.send_json({"type": "transcript", "text": part.text})
                    if getattr(sc, "turn_complete", False):
                        await websocket.send_json({"type": "turn_complete"})

            t_in = asyncio.create_task(_pump_client_to_gemini())
            t_out = asyncio.create_task(_pump_gemini_to_client())
            done, pending = await asyncio.wait(
                {t_in, t_out}, return_when=asyncio.FIRST_COMPLETED
            )
            for p in pending:
                p.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            for d in done:
                exc = d.exception()
                if exc and not isinstance(exc, WebSocketDisconnect):
                    raise exc
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json(
                {
                    "type": "status",
                    "status": "fallback_required",
                    "reason": f"Live audio unavailable ({type(exc).__name__}): {exc}",
                }
            )
            await websocket.close(code=1011)
        except Exception:
            pass
