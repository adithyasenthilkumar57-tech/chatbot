"""Official Google GenAI SDK wrapper with key resolution, retries, timeout, and live validation."""

import base64
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from google import genai
from google.genai import types
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.core.security import decrypt_secret, mask_api_key
from app.models.user import UserSettings


class GeminiNotConfiguredError(RuntimeError):
    """Raised when neither user nor environment provides a valid GEMINI_API_KEY."""


@dataclass
class ResolvedGeminiKey:
    api_key: str | None
    source: str  # "user" | "environment" | "none"
    hint: str | None


async def resolve_user_gemini_key(db: AsyncSession, user_id: str) -> ResolvedGeminiKey:
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()
    if settings_row and settings_row.encrypted_gemini_api_key:
        decrypted = decrypt_secret(settings_row.encrypted_gemini_api_key)
        if decrypted:
            return ResolvedGeminiKey(
                api_key=decrypted,
                source="user",
                hint=settings_row.gemini_key_hint or mask_api_key(decrypted),
            )

    env_key = get_settings().active_gemini_api_key
    if env_key:
        return ResolvedGeminiKey(
            api_key=env_key,
            source="environment",
            hint=None,
        )

    return ResolvedGeminiKey(api_key=None, source="none", hint=None)


def _is_retryable_genai_error(exc: BaseException) -> bool:
    if isinstance(exc, APIError):
        code = getattr(exc, "code", None)
        return code in {429, 500, 502, 503, 504}
    return isinstance(exc, (TimeoutError, OSError))


class GeminiClientService:
    """Thread-safe, per-request Google GenAI client wrapper."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        settings = get_settings()
        timeout_ms = settings.gemini_timeout_seconds * 1000
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        self.live_client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version="v1beta", timeout=timeout_ms),
        )

    @retry(
        retry=retry_if_exception(_is_retryable_genai_error),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.6, min=0.6, max=4.0),
        reraise=True,
    )
    async def validate_connection(self) -> dict[str, Any]:
        """Validate the Gemini API key and enumerate available models from the live API."""
        models: list[str] = []
        pager = await self.client.aio.models.list(config={"page_size": 25})
        async for model in pager:
            name = getattr(model, "name", "")
            if name:
                models.append(name.removeprefix("models/"))
            if len(models) >= 25:
                break
        return {"connected": True, "available_models_sample": models}

    async def list_live_chat_models(self) -> list[dict[str, Any]]:
        """Fast, single-attempt lookup of live Gemini chat models supporting generateContent."""
        probe_client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=4500),
        )
        excluded_tokens = (
            "embedding",
            "imagen",
            "veo",
            "lyria",
            "aqa",
            "-tts",
            "-transcribe",
            "-live",
            "robotics",
        )
        models: list[dict[str, Any]] = []
        pager = await probe_client.aio.models.list(config={"page_size": 50})
        async for model in pager:
            raw_name = str(getattr(model, "name", "") or "").strip()
            mid = raw_name.removeprefix("models/")
            low = mid.lower()
            if not mid or not low.startswith("gemini"):
                continue
            if any(tok in low for tok in excluded_tokens):
                continue
            actions = list(getattr(model, "supported_actions", None) or [])
            if actions and "generateContent" not in actions:
                continue
            display_name = str(getattr(model, "display_name", "") or "").strip()
            models.append(
                {
                    "id": mid,
                    "label": display_name or mid,
                    "tier": "live",
                    "capabilities": ["text", "streaming"],
                    "recommended_for": str(getattr(model, "description", "") or "Verified live Gemini model")[:140],
                }
            )
            if len(models) >= 40:
                break
        return models

    async def stream_generate(
        self,
        *,
        model: str,
        contents: list[types.Content] | str,
        config: types.GenerateContentConfig,
    ) -> AsyncIterator[types.GenerateContentResponse]:
        last_exc: Exception | None = None
        stream = None
        for attempt in range(2):
            try:
                stream = await self.client.aio.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=config,
                )
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                if attempt == 0 and _is_retryable_genai_error(exc):
                    import asyncio
                    await asyncio.sleep(0.5)
                    continue
                raise
        if last_exc is not None or stream is None:
            raise last_exc or RuntimeError("Failed to open Gemini stream.")
        async for chunk in stream:
            yield chunk

    @retry(
        retry=retry_if_exception(_is_retryable_genai_error),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=3.0),
        reraise=True,
    )
    async def generate_multimodal_image_analysis(
        self,
        *,
        model: str,
        image_base64: str,
        mime_type: str,
        prompt: str,
        system_instruction: str,
    ) -> tuple[str, dict[str, int]]:
        raw_bytes = base64.b64decode(image_base64)
        parts = [
            types.Part.from_bytes(data=raw_bytes, mime_type=mime_type),
            types.Part.from_text(text=prompt),
        ]
        response = await self.client.aio.models.generate_content(
            model=model,
            contents=parts,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3,
            ),
        )
        usage = getattr(response, "usage_metadata", None)
        usage_dict = {
            "input_tokens": int(getattr(usage, "prompt_token_count", 0) or 0),
            "output_tokens": int(getattr(usage, "candidates_token_count", 0) or 0),
            "total_tokens": int(getattr(usage, "total_token_count", 0) or 0),
        }
        return (response.text or ""), usage_dict
