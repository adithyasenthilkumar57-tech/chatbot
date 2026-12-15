"""Official Google GenAI SDK wrapper with key resolution, retries, timeout, and live validation."""

import asyncio
import base64
from collections.abc import AsyncIterator
from dataclasses import dataclass
import hashlib
import time
from typing import Any

from google import genai
from google.genai import types
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.ai.models_registry import DEPRECATED_GEMINI_MODELS, is_non_chat_model
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.core.security import decrypt_secret, mask_api_key
from app.models.user import UserSettings

GEMINI_STREAM_MAX_RETRIES = 3
GEMINI_BACKOFF_BASE_SECONDS = 0.6
GEMINI_BACKOFF_MAX_SECONDS = 3.2
GEMINI_MODELS_CACHE_TTL_SECONDS = 60.0
_gemini_live_models_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def clear_gemini_models_cache() -> None:
    """Clear cached live Gemini models (used after 404 errors and in tests)."""
    _gemini_live_models_cache.clear()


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


def extract_gemini_error_info(exc: BaseException) -> tuple[int | None, str, str]:
    """Extract normalized (http_code, status_str, clean_message) from google-genai APIError."""
    if isinstance(exc, APIError):
        code = getattr(exc, "code", None)
        status_str = str(getattr(exc, "status", "") or "")
        msg = str(getattr(exc, "message", "") or str(exc) or "")
        details = getattr(exc, "details", None)
        if isinstance(details, dict):
            err_block = details.get("error") if isinstance(details.get("error"), dict) else details
            if not status_str:
                status_str = str(err_block.get("status") or "")
            if err_block.get("message"):
                msg = str(err_block["message"])
            if not code and err_block.get("code") is not None:
                try:
                    code = int(err_block["code"])
                except (TypeError, ValueError):
                    pass
        return code, status_str.upper(), redact_secrets(msg)
    return None, "", redact_secrets(str(exc) or type(exc).__name__)


def is_gemini_timeout_or_network_error(exc: BaseException) -> bool:
    """Detect Python, httpx, and google-genai httpx2 timeout/transport exceptions."""
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, OSError)):
        return True
    name = type(exc).__name__.lower()
    mod = type(exc).__module__.lower()
    return ("timeout" in name or "connect" in name or "network" in name or "transport" in name) and (
        "http" in mod or "ssl" in mod or "socket" in mod or "asyncio" in mod
    )


def _is_transient_gemini_error(exc: BaseException) -> bool:
    """Return True ONLY for temporary Gemini service failures (503/500/502/504 & network timeouts), never permanent errors."""
    if isinstance(exc, APIError):
        code, status_str, msg = extract_gemini_error_info(exc)
        low = msg.lower()
        if code in {400, 401, 403, 404, 429}:
            return False
        if code in {500, 502, 503, 504}:
            return True
        return status_str in {"UNAVAILABLE", "INTERNAL", "DEADLINE_EXCEEDED"} or any(
            tok in low for tok in ("high demand", "temporarily unavailable", "overloaded")
        )
    return is_gemini_timeout_or_network_error(exc)


_is_retryable_genai_error = _is_transient_gemini_error


def _compute_backoff_delay(attempt_index: int, base_seconds: float = GEMINI_BACKOFF_BASE_SECONDS) -> float:
    return min(base_seconds * (2**attempt_index), GEMINI_BACKOFF_MAX_SECONDS)


class GeminiClientService:
    """Thread-safe, per-request Google GenAI client wrapper."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._cache_key = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
        settings = get_settings()
        timeout_ms = min(settings.gemini_timeout_seconds * 1000, 20000)
        single_attempt_retry = types.HttpRetryOptions(attempts=1)
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms, retry_options=single_attempt_retry),
        )
        self.live_client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=timeout_ms,
                retry_options=single_attempt_retry,
            ),
        )

    def invalidate_models_cache(self) -> None:
        _gemini_live_models_cache.pop(self._cache_key, None)

    @retry(
        retry=retry_if_exception(_is_transient_gemini_error),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.6, min=0.6, max=3.2),
        reraise=True,
    )
    async def validate_connection(self) -> dict[str, Any]:
        """Validate the Gemini API key and enumerate active chat models from the live API."""
        models: list[str] = []
        pager = await self.client.aio.models.list(config={"page_size": 50})
        async for model in pager:
            name = getattr(model, "name", "")
            mid = name.removeprefix("models/")
            if (
                mid
                and mid.lower().startswith("gemini")
                and not is_non_chat_model(mid)
                and mid.lower() not in DEPRECATED_GEMINI_MODELS
            ):
                models.append(mid)
            if len(models) >= 25:
                break
        return {"connected": True, "available_models_sample": models}

    async def verify_model_available(self, model_id: str) -> tuple[bool, str | None]:
        """Verify with the Gemini API that `model_id` exists, supports text generation, and is not retired."""
        cleaned = (model_id or "").strip().removeprefix("models/")
        if not cleaned:
            return False, "No Gemini model ID provided."
        if cleaned.lower() in DEPRECATED_GEMINI_MODELS:
            return (
                False,
                f"Gemini model '{cleaned}' is no longer available to this API tier. Choose an active model such as gemini-3.5-flash-lite or gemini-4-hydrogen.",
            )
        probe_client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=5000, retry_options=types.HttpRetryOptions(attempts=1)),
        )
        try:
            info = await probe_client.aio.models.get(model=cleaned)
        except APIError as exc:
            code, _, msg = extract_gemini_error_info(exc)
            if code == 404:
                return False, f"Gemini model '{cleaned}' was not found (HTTP 404): {msg[:160]}"
            if code in {401, 403} or (code == 400 and "api key" in msg.lower()):
                return False, "Gemini API authentication failed while verifying model availability."
            if code == 503:
                return False, f"Gemini service temporarily unavailable (HTTP 503) while verifying '{cleaned}'."
            return False, f"Could not verify Gemini model '{cleaned}' (HTTP {code}): {msg[:160]}"
        except Exception as exc:
            if is_gemini_timeout_or_network_error(exc):
                return False, f"Timed out verifying Gemini model '{cleaned}'."
            raise

        actions = list(getattr(info, "supported_actions", None) or [])
        if actions and "generateContent" not in actions:
            return False, f"Gemini model '{cleaned}' does not support text chat (supported_actions={actions})."
        return True, None

    async def list_live_chat_models(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Cached live lookup of Gemini chat models supporting generateContent via models.list()."""
        if not force_refresh:
            cached = _gemini_live_models_cache.get(self._cache_key)
            if cached and (time.monotonic() - cached[0]) < GEMINI_MODELS_CACHE_TTL_SECONDS:
                return list(cached[1])

        probe_client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=4500, retry_options=types.HttpRetryOptions(attempts=1)),
        )
        models: list[dict[str, Any]] = []
        pager = await probe_client.aio.models.list(config={"page_size": 50})
        async for model in pager:
            raw_name = str(getattr(model, "name", "") or "").strip()
            mid = raw_name.removeprefix("models/")
            low = mid.lower()
            if not mid or not low.startswith("gemini"):
                continue
            if is_non_chat_model(low) or low in DEPRECATED_GEMINI_MODELS:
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
        _gemini_live_models_cache[self._cache_key] = (time.monotonic(), list(models))
        return models

    async def stream_generate(
        self,
        *,
        model: str,
        contents: list[types.Content] | str,
        config: types.GenerateContentConfig,
        max_retries: int = GEMINI_STREAM_MAX_RETRIES,
        retry_base_seconds: float = GEMINI_BACKOFF_BASE_SECONDS,
    ) -> AsyncIterator[types.GenerateContentResponse]:
        last_exc: Exception | None = None
        network_timeouts = 0
        for attempt in range(max_retries + 1):
            emitted_any = False
            try:
                stream = await self.client.aio.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=config,
                )
                async for chunk in stream:
                    emitted_any = True
                    yield chunk
                return
            except Exception as exc:
                last_exc = exc
                code, _, _ = extract_gemini_error_info(exc)
                if code == 404:
                    self.invalidate_models_cache()
                if is_gemini_timeout_or_network_error(exc):
                    network_timeouts += 1
                    if network_timeouts > 1:
                        raise
                if not emitted_any and attempt < max_retries and _is_transient_gemini_error(exc):
                    await asyncio.sleep(_compute_backoff_delay(attempt, retry_base_seconds))
                    continue
                raise
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Failed to open Gemini stream.")

    @retry(
        retry=retry_if_exception(_is_transient_gemini_error),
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
