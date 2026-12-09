"""Modular AI provider abstraction supporting Gemini API and OpenAI-compatible local/custom LLMs."""

from collections.abc import AsyncIterator
import json
import httpx


async def stream_openai_compatible(
    *,
    base_url: str,
    model: str,
    system_instruction: str,
    messages: list[dict[str, str]],
    api_key: str | None = None,
    timeout_seconds: int = 45,
) -> AsyncIterator[str]:
    """Stream text deltas from Ollama / LM Studio / vLLM / custom fine-tuned OpenAI-compatible endpoints."""
    clean_base = base_url.rstrip("/")
    endpoint = clean_base if clean_base.endswith("/chat/completions") else f"{clean_base}/chat/completions"

    payload = {
        "model": model,
        "stream": True,
        "messages": [{"role": "system", "content": system_instruction}] + messages,
        "temperature": 0.6,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    async with httpx.AsyncClient(timeout=float(timeout_seconds), trust_env=False) as client:
        async with client.stream("POST", endpoint, json=payload, headers=headers) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="replace")[:300]
                raise RuntimeError(f"Local/Custom LLM HTTP {resp.status_code}: {body}")

            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content")
                    if delta:
                        yield str(delta)
                except Exception:
                    continue


async def check_openai_compatible_health(base_url: str) -> dict:
    clean_base = base_url.rstrip("/")
    url = f"{clean_base}/models"
    try:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            r = await client.get(url)
            if r.status_code == 200:
                data = r.json()
                models = [m.get("id") for m in data.get("data", []) if isinstance(m, dict)]
                return {"connected": True, "models": models[:25]}
            return {"connected": False, "error": f"HTTP {r.status_code}"}
    except Exception as exc:
        return {"connected": False, "error": f"{type(exc).__name__}: {exc}"}
