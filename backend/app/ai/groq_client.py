"""Groq Cloud API Adapter using Groq's OpenAI-compatible API, encrypted key vault, live model discovery, and error classification."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
import json
from typing import Any
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret, mask_api_key
from app.models.user import UserSettings

GROQ_API_BASE = "https://api.groq.com/openai/v1"

# Fallback metadata labels enriched dynamically from live GET /models when connected
RECOMMENDED_GROQ_MODELS: list[dict[str, Any]] = [
    {
        "id": "llama-3.3-70b-versatile",
        "label": "Llama 3.3 70B Versatile",
        "tier": "flagship",
        "capabilities": ["text", "streaming", "code", "reasoning"],
        "recommended_for": "General purpose flagship reasoning, explanations & coding",
    },
    {
        "id": "llama-3.1-8b-instant",
        "label": "Llama 3.1 8B Instant",
        "tier": "fast",
        "capabilities": ["text", "streaming", "code"],
        "recommended_for": "Ultra-fast responses & lightweight daily tasks",
    },
    {
        "id": "meta-llama/llama-4-scout-17b-16e-instruct",
        "label": "Llama 4 Scout 17B",
        "tier": "balanced",
        "capabilities": ["text", "streaming", "code"],
        "recommended_for": "Fast multi-turn conversations & structured output",
    },
    {
        "id": "qwen/qwen3-32b",
        "label": "Qwen 3 32B",
        "tier": "reasoning",
        "capabilities": ["text", "streaming", "code", "reasoning"],
        "recommended_for": "Step-by-step math, debugging & coding depth",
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
            hint=mask_api_key(env_key),
        )

    return ResolvedGroqKey(api_key=None, source="none", hint=None)


def _classify_groq_http_error(status_code: int, body_text: str) -> GroqProviderError:
    low = body_text.lower()
    if status_code in {401, 403}:
        return GroqProviderError(
            "Groq API authentication failed. Please check or replace GROQ_API_KEY.",
            category="auth_error",
            status_code=status_code,
        )
    if status_code == 429 or "rate_limit" in low or "quota" in low:
        return GroqProviderError(
            f"Groq rate limit or free-tier quota reached (HTTP {status_code}).",
            category="quota_exhausted",
            status_code=status_code,
        )
    if status_code == 404 or "model_not_found" in low or "decommissioned" in low:
        return GroqProviderError(
            f"Requested Groq model is unavailable or deprecated (HTTP {status_code}).",
            category="model_unavailable",
            status_code=status_code,
        )
    if status_code >= 500:
        return GroqProviderError(
            f"Groq service temporarily unavailable (HTTP {status_code}).",
            category="transient",
            status_code=status_code,
        )
    return GroqProviderError(
        f"Groq rejected the request (HTTP {status_code}): {body_text[:200]}",
        category="invalid_request",
        status_code=status_code,
    )


class GroqClientService:
    """Async Groq REST API wrapper (chat completions, live model discovery, validation)."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def list_live_models(self) -> list[dict[str, Any]]:
        """Query Groq's current /models catalogue without relying purely on hardcoded IDs."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{GROQ_API_BASE}/models", headers=headers)
            if resp.status_code >= 400:
                raise _classify_groq_http_error(resp.status_code, resp.text)
            data = resp.json().get("data", [])

        models: list[dict[str, Any]] = []
        for item in data:
            mid = str(item.get("id", "")).strip()
            if not mid or "whisper" in mid.lower() or "guard" in mid.lower() or "tts" in mid.lower():
                continue
            models.append(
                {
                    "id": mid,
                    "label": mid,
                    "owned_by": item.get("owned_by", "Groq"),
                    "context_window": item.get("context_window"),
                    "active": item.get("active", True),
                }
            )
        models.sort(key=lambda m: m["id"])
        return models

    async def validate_connection(self) -> dict[str, Any]:
        try:
            live = await self.list_live_models()
            return {
                "connected": True,
                "models": [m["id"] for m in live],
                "model_count": len(live),
            }
        except GroqProviderError as exc:
            return {
                "connected": False,
                "error_category": exc.category,
                "error": str(exc),
                "models": [],
            }
        except Exception as exc:
            return {
                "connected": False,
                "error_category": "transient",
                "error": f"{type(exc).__name__}: {exc}",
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

        try:
            async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
                async with client.stream(
                    "POST", f"{GROQ_API_BASE}/chat/completions", json=payload, headers=headers
                ) as resp:
                    if resp.status_code >= 400:
                        raw_err = (await resp.aread()).decode("utf-8", errors="replace")
                        raise _classify_groq_http_error(resp.status_code, raw_err)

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
                                yield {"type": "token", "text": str(delta)}
        except GroqProviderError:
            raise
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise GroqProviderError(
                f"Network error contacting Groq API: {type(exc).__name__}",
                category="transient",
            ) from exc
