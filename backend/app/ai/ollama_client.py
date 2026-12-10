"""Local Ollama adapter: fast Windows IPv4 loopback detection, model list, and free local inference."""

from collections.abc import AsyncIterator
from typing import Any
import httpx

from app.ai.providers import stream_openai_compatible


def _prefer_ipv4_loopback(base_url: str) -> str:
    clean = base_url.rstrip("/")
    if clean.endswith("/v1"):
        clean = clean[:-3]
    # On Windows, 'localhost' often stalls trying IPv6 ::1 before IPv4 127.0.0.1
    return clean.replace("://localhost", "://127.0.0.1")


async def check_ollama_status(base_url: str = "http://localhost:11434") -> dict[str, Any]:
    """Detect whether Ollama is running locally and list installed models. Never fabricates availability."""
    clean = _prefer_ipv4_loopback(base_url)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(1.5, connect=0.5), trust_env=False) as client:
            resp = await client.get(f"{clean}/api/tags")
            if resp.status_code != 200:
                return {
                    "connected": False,
                    "base_url": clean,
                    "models": [],
                    "error": f"Ollama returned HTTP {resp.status_code}",
                }
            data = resp.json()
            models = [
                str(m.get("name"))
                for m in (data.get("models") or [])
                if isinstance(m, dict) and m.get("name")
            ]
            return {
                "connected": True,
                "base_url": clean,
                "models": models,
                "error": None if models else "Ollama is running, but no models are installed (run: ollama pull llama3.2).",
            }
    except Exception as exc:
        return {
            "connected": False,
            "base_url": clean,
            "models": [],
            "error": f"Ollama is not running at {clean} ({type(exc).__name__}). Start Ollama (`ollama serve`) for free offline fallback.",
        }


async def stream_ollama_chat(
    *,
    base_url: str,
    model: str,
    system_instruction: str,
    messages: list[dict[str, str]],
    timeout_seconds: int = 90,
) -> AsyncIterator[str]:
    """Stream completions from local Ollama OpenAI-compatible endpoint."""
    clean = _prefer_ipv4_loopback(base_url)
    v1_url = f"{clean}/v1"
    async for chunk in stream_openai_compatible(
        base_url=v1_url,
        model=model,
        system_instruction=system_instruction,
        messages=messages,
        timeout_seconds=timeout_seconds,
    ):
        yield chunk
