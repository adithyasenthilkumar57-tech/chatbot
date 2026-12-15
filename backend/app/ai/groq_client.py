"""Groq Cloud API Adapter using Groq's OpenAI-compatible API, encrypted key vault, live model discovery, and error classification."""

from collections.abc import AsyncIterator
import asyncio
from dataclasses import dataclass
import hashlib
import json
import time
from typing import Any
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models_registry import DEPRECATED_GROQ_MODELS, is_non_chat_model
from app.core.config import get_settings
from app.core.logging import redact_secrets
from app.core.security import decrypt_secret, mask_api_key
from app.models.user import UserSettings

GROQ_API_BASE = "https://api.groq.com/openai/v1"
GROQ_MODELS_CACHE_TTL_SECONDS = 60.0
_groq_live_models_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}

# Verified active Groq production chat models (also verified/enriched live from GET /openai/v1/models)
RECOMMENDED_GROQ_MODELS: list[dict[str, Any]] = [
    {
        "id": "openai/gpt-oss-120b",
        "label": "GPT-OSS 120B",
        "tier": "flagship",
        "capabilities": ["text", "streaming", "code", "reasoning"],
        "recommended_for": "Default ECHO production chat, coding & deep reasoning",
    },
    {
        "id": "openai/gpt-oss-20b",
        "label": "GPT-OSS 20B",
        "tier": "fast",
        "capabilities": ["text", "streaming", "code"],
        "recommended_for": "Ultra-fast production responses & lightweight daily tasks",
    },
    {
        "id": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B",
        "tier": "balanced",
        "capabilities": ["text", "streaming", "code", "reasoning"],
        "recommended_for": "Multilingual reasoning, coding & tool-use workflows",
    },
]


@dataclass
class ResolvedGroqKey:
    api_key: str | None
    source: str  # "user" | "environment" | "none"
    hint: str | None


class GroqProviderError(RuntimeError):
    """Typed Groq API error separating auth errors from retryable quota/rate/transient failures."""

    def __init__(self, message: str, *, category: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.category = category  # "auth_error" | "quota_exhausted" | "model_unavailable" | "transient" | "invalid_request"
        self.status_code = status_code

    @property
    def is_fallback_eligible(self) -> bool:
        return self.category in {"quota_exhausted", "transient", "model_unavailable", "auth_error"}


async def resolve_user_groq_key(db: AsyncSession, user_id: str) -> ResolvedGroqKey:
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()
    if settings_row and settings_row.encrypted_groq_api_key:
        decrypted = decrypt_secret(settings_row.encrypted_groq_api_key)
        if decrypted:
            return ResolvedGroqKey(
                api_key=decrypted,
                source="user",
                hint=settings_row.groq_key_hint or mask_api_key(decrypted),
            )

    env_key = get_settings().active_groq_api_key
    if env_key:
        return ResolvedGroqKey(
            api_key=env_key,
            source="environment",
            hint=None,
        )

    return ResolvedGroqKey(api_key=None, source="none", hint=None)


def _classify_groq_http_error(status_code: int, body_text: str) -> GroqProviderError:
    safe_body = redact_secrets(body_text or "")
    err_msg = safe_body
    err_code = ""
    try:
        parsed = json.loads(safe_body)
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
            err_msg = str(parsed["error"].get("message") or safe_body)
            err_code = str(parsed["error"].get("code") or "").lower()
    except Exception:
        pass
    low = f"{err_code} {err_msg}".lower()
    if status_code in {401, 403}:
        return GroqProviderError(
            "Central Groq API authentication failed. Please ask an administrator to verify the backend GROQ_API_KEY.",
            category="auth_error",
            status_code=status_code,
        )
    if (
        status_code == 404
        or err_code in {"model_not_found", "model_decommissioned"}
        or "model_not_found" in low
        or "decommissioned" in low
        or "does not exist" in low
    ):
        return GroqProviderError(
            f"Requested Groq model is unavailable or deprecated (HTTP {status_code}): {err_msg[:180]}. Select an active model such as openai/gpt-oss-120b, openai/gpt-oss-20b, or qwen/qwen3.8-27b.",
            category="model_unavailable",
            status_code=404 if status_code == 400 else status_code,
        )
    if status_code == 429 or "rate_limit" in low or "quota" in low:
        return GroqProviderError(
            f"Groq rate limit or usage quota reached (HTTP {status_code}). Check your Groq Console plan and limits, or try another model.",
            category="quota_exhausted",
            status_code=status_code,
        )
    if status_code >= 500:
        return GroqProviderError(
            f"Groq service temporarily unavailable (HTTP {status_code}).",
            category="transient",
            status_code=status_code,
        )
    return GroqProviderError(
        f"Groq rejected the request (HTTP {status_code}): {err_msg[:200]}",
        category="invalid_request",
        status_code=status_code,
    )


def clear_groq_models_cache() -> None:
    """Clear in-memory cached live Groq models (used after 404 errors and in tests)."""
    _groq_live_models_cache.clear()


class GroqClientService:
    """Async Groq REST API wrapper (chat completions, live model discovery, validation)."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._cache_key = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]

    def invalidate_models_cache(self) -> None:
        _groq_live_models_cache.pop(self._cache_key, None)

    async def list_live_models(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Query Groq's current /models catalogue without relying purely on hardcoded IDs."""
        if not force_refresh:
            cached = _groq_live_models_cache.get(self._cache_key)
            if cached and (time.monotonic() - cached[0]) < GROQ_MODELS_CACHE_TTL_SECONDS:
                return list(cached[1])

        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{GROQ_API_BASE}/models", headers=headers)
            if resp.status_code >= 400:
                raise _classify_groq_http_error(resp.status_code, resp.text)
            data = resp.json().get("data", [])

        models: list[dict[str, Any]] = []
        for item in data:
            mid = str(item.get("id", "")).strip()
            if not mid or item.get("active") is False or is_non_chat_model(mid):
                continue
            models.append(
                {
                    "id": mid,
                    "label": mid,
                    "owned_by": item.get("owned_by", "Groq"),
                    "context_window": item.get("context_window"),
                    "active": item.get("active", True),
                    "capabilities": ["text", "streaming"],
                }
            )
        models.sort(key=lambda m: m["id"])
        _groq_live_models_cache[self._cache_key] = (time.monotonic(), list(models))
        return models

    async def verify_model_available(self, model_id: str) -> tuple[bool, list[str], str | None]:
        """Verify via Groq /models API whether `model_id` is active on this account."""
        live = await self.list_live_models()
        live_ids = [m["id"] for m in live]
        if model_id in live_ids:
            return True, live_ids, None
        sample = ", ".join(live_ids[:5]) or "openai/gpt-oss-120b"
        return (
            False,
            live_ids,
            f"Groq model '{model_id}' is unavailable or deprecated on your Groq account (HTTP 404). Active Groq models: {sample}.",
        )

    async def validate_connection(self) -> dict[str, Any]:
        try:
            live = await self.list_live_models(force_refresh=True)
            live_ids = [m["id"] for m in live]
            default_cfg_model = get_settings().groq_model
            return {
                "connected": True,
                "models": live_ids,
                "model_count": len(live),
                "default_model_available": (default_cfg_model in live_ids) if live_ids else False,
            }
        except GroqProviderError as exc:
            return {
                "connected": False,
                "error_category": exc.category,
                "error": redact_secrets(str(exc)),
                "models": [],
            }
        except Exception as exc:
            return {
                "connected": False,
                "error_category": "transient",
                "error": redact_secrets(f"{type(exc).__name__}: {exc}"),
                "models": [],
            }

    async def stream_chat(
        self,
        *,
        model: str,
        system_instruction: str,
        messages: list[dict[str, str]],
        temperature: float = 0.65,
        timeout_seconds: int = 45,
        max_retries: int = 2,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield normalized text deltas & final usage dict from Groq SSE chat completions."""
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": temperature,
            "messages": [{"role": "system", "content": system_instruction}] + messages,
        }

        last_err: GroqProviderError | None = None
        for attempt in range(max_retries + 1):
            emitted_any = False
            try:
                async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
                    async with client.stream(
                        "POST", f"{GROQ_API_BASE}/chat/completions", json=payload, headers=headers
                    ) as resp:
                        if resp.status_code >= 400:
                            raw_err = (await resp.aread()).decode("utf-8", errors="replace")
                            err_obj = _classify_groq_http_error(resp.status_code, raw_err)
                            if err_obj.category == "model_unavailable":
                                self.invalidate_models_cache()
                            raise err_obj

                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data:"):
                                continue
                            chunk_str = line[5:].strip()
                            if chunk_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(chunk_str)
                            except json.JSONDecodeError:
                                continue

                            usage = chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage")
                            if usage:
                                yield {
                                    "type": "usage",
                                    "input_tokens": int(usage.get("prompt_tokens", 0) or 0),
                                    "output_tokens": int(usage.get("completion_tokens", 0) or 0),
                                    "total_tokens": int(usage.get("total_tokens", 0) or 0),
                                }

                            choices = chunk.get("choices") or []
                            if choices:
                                delta = (choices[0].get("delta") or {}).get("content")
                                if delta:
                                    emitted_any = True
                                    yield {"type": "token", "text": str(delta)}
                return
            except GroqProviderError as exc:
                last_err = exc
                if not emitted_any and attempt < max_retries and exc.category == "transient":
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_err = GroqProviderError(
                    f"Network error contacting Groq API: {type(exc).__name__}",
                    category="transient",
                )
                if not emitted_any and attempt < max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_err from exc
        if last_err is not None:
            raise last_err


def merge_groq_catalog(live_models: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Return active Groq chat models, restricting strictly to verified live models when Groq API responded."""
    if live_models:
        live_by_id: dict[str, dict[str, Any]] = {}
        for live in live_models:
            mid = str(live.get("id", "")).strip()
            if not mid or is_non_chat_model(mid):
                continue
            live_by_id[mid] = live

        if live_by_id:
            ordered: list[dict[str, Any]] = []
            seen: set[str] = set()
            for rec in RECOMMENDED_GROQ_MODELS:
                mid = rec["id"]
                if mid in live_by_id:
                    live = live_by_id[mid]
                    ordered.append(
                        {
                            **rec,
                            "context_window": live.get("context_window"),
                            "verified_live": True,
                        }
                    )
                    seen.add(mid)
            for mid in sorted(live_by_id):
                if mid in seen or mid.lower() in DEPRECATED_GROQ_MODELS:
                    continue
                live = live_by_id[mid]
                ordered.append(
                    {
                        "id": mid,
                        "label": live.get("label") or mid,
                        "tier": "live",
                        "capabilities": live.get("capabilities") or ["text", "streaming"],
                        "recommended_for": f"Live Groq model ({live.get('owned_by', 'Groq')})",
                        "context_window": live.get("context_window"),
                        "verified_live": True,
                    }
                )
            if ordered:
                return ordered

    # Without a live provider catalog, only expose the live-verified default model.
    return [{**RECOMMENDED_GROQ_MODELS[0], "verified_live": False}]
