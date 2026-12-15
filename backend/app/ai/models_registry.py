"""Configurable Gemini model catalog & resilient fallback helpers."""

from dataclasses import dataclass
from app.core.config import DEPRECATED_GROQ_MODELS, get_settings


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    tier: str
    capabilities: tuple[str, ...]
    recommended_for: str


DEPRECATED_GEMINI_MODELS: frozenset[str] = frozenset(
    {
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-4-argon",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-1.5-pro",
        "gemini-1.5-flash",
    }
)


def is_non_chat_model(model_id: str) -> bool:
    """Return True if a model ID represents an audio, image, guardrail, embedding, or non-chat endpoint."""
    low = (model_id or "").strip().lower()
    if not low:
        return True
    return any(tok in low for tok in _NON_CHAT_MODEL_TOKENS)


def get_supported_models() -> list[ModelSpec]:
    s = get_settings()
    configured_default = (s.gemini_model or "").strip()
    candidates: list[ModelSpec] = []
    if configured_default and configured_default.lower() not in DEPRECATED_GEMINI_MODELS:
        candidates.append(
            ModelSpec(
                id=configured_default,
                label=f"{configured_default} (Configured Default)",
                tier="balanced",
                capabilities=("text", "multimodal", "streaming", "tools", "structured"),
                recommended_for="Default ECHO companion intelligence, multimodal vision, and tools",
            )
        )
    candidates.extend(
        [
            ModelSpec(
                id="gemini-4-hydrogen",
                label="Gemini 4 Hydrogen",
                tier="flagship",
                capabilities=("text", "multimodal", "streaming", "tools", "structured"),
                recommended_for="Fast, dependable ECHO intelligence, multimodal vision, and agentic tools",
            ),
            ModelSpec(
                id=s.gemini_reasoning_model,
                label="Gemini 4 Carbon",
                tier="reasoning",
                capabilities=("text", "multimodal", "streaming", "tools", "structured", "deep_thinking"),
                recommended_for="Deep research, architecture planning, and complex reasoning",
            ),
            ModelSpec(
                id="gemini-4-neon",
                label="Gemini 4 Neon",
                tier="frontier-fast",
                capabilities=("text", "multimodal", "streaming", "tools", "structured"),
                recommended_for="High-velocity autonomous execution and research",
            ),
            ModelSpec(
                id="gemini-3.5-flash-lite",
                label="Gemini 3.5 Flash-Lite",
                tier="lite",
                capabilities=("text", "streaming", "structured"),
                recommended_for="Ultra-low-latency verified fast tier (live API populates additional models)",
            ),
            ModelSpec(
                id=s.gemini_live_model,
                label="Gemini 4 Live (Voice)",
                tier="realtime-audio",
                capabilities=("live_audio", "bidirectional_ws", "barge_in"),
                recommended_for="Low-latency natural voice conversations",
            ),
            ModelSpec(
                id=s.gemini_tts_model,
                label="Gemini 3.8 Flash TTS",
                tier="tts",
                capabilities=("audio_output",),
                recommended_for="Natural character speech synthesis",
            ),
            ModelSpec(
                id=s.gemini_stt_model,
                label="Gemini Speech-to-Text",
                tier="stt",
                capabilities=("audio_input",),
                recommended_for="Fallback speech-to-text transcription",
            ),
        ]
    )
    seen = set()
    unique: list[ModelSpec] = []
    for item in candidates:
        if item.id not in seen:
            seen.add(item.id)
            unique.append(item)
    return unique


_NON_GEMINI_CHAT_PREFIXES = (
    "llama-",
    "openai/",
    "qwen/",
    "mixtral-",
    "deepseek-",
    "meta-llama/",
    "whisper",
)
_NON_CHAT_MODEL_TOKENS = (
    "embedding",
    "imagen",
    "veo",
    "lyria",
    "aqa",
    "-tts",
    "-transcribe",
    "-live",
    "-image",
    "nano-banana",
    "computer-use",
    "deep-research",
    "robotics",
    "whisper",
    "guard",
    "orpheus",
    "playai",
    "safeguard",
    "compound",
)


def validate_provider_model_id(
    provider: str,
    model_id: str | None,
    *,
    live_model_ids: set[str] | None = None,
) -> tuple[bool, str | None]:
    """Validate that an explicit model ID belongs to the target provider's active chat catalog."""
    if model_id is None or not model_id.strip():
        return True, None
    cleaned = model_id.strip()
    if len(cleaned) > 96 or any(ch.isspace() for ch in cleaned):
        return False, "Model ID must not contain whitespace or exceed 96 characters."

    low = cleaned.lower()
    if is_non_chat_model(low):
        return (
            False,
            f"Model '{cleaned}' is not a text chat model. Please choose a supported {provider.upper()} chat model.",
        )

    if provider == "groq":
        if low.startswith("gemini"):
            return (
                False,
                f"Model '{cleaned}' belongs to Google Gemini, not Groq. Select a Groq model such as openai/gpt-oss-120b.",
            )
        if live_model_ids is not None and cleaned not in live_model_ids:
            sample = ", ".join(sorted(live_model_ids)[:4]) or "openai/gpt-oss-120b"
            return (
                False,
                f"Groq model '{cleaned}' is not active or available for this account (HTTP 404). Available models: {sample}.",
            )
        if low in DEPRECATED_GROQ_MODELS and (live_model_ids is None or cleaned not in live_model_ids):
            return (
                False,
                f"Groq model '{cleaned}' is deprecated or decommissioned. Select a supported Groq model such as openai/gpt-oss-120b, openai/gpt-oss-20b, or qwen/qwen3.8-27b.",
            )
        return True, None

    if provider == "gemini":
        if low.startswith(_NON_GEMINI_CHAT_PREFIXES) or not low.startswith("gemini"):
            return (
                False,
                f"Model '{cleaned}' is not a valid Google Gemini chat model. Choose a Gemini model such as gemini-3.5-flash-lite or gemini-4-hydrogen.",
            )
        if low in DEPRECATED_GEMINI_MODELS and (live_model_ids is None or cleaned not in live_model_ids):
            return (
                False,
                f"Gemini model '{cleaned}' is retired/unavailable for this API tier. Select an active Gemini model such as gemini-3.5-flash-lite or gemini-4-hydrogen.",
            )
        return True, None

    return True, None


def resolve_chat_model(
    requested: str | None,
    user_preferred: str | None = None,
    *,
    strict: bool = False,
) -> str:
    settings = get_settings()
    allowed = {m.id for m in get_supported_models() if "text" in m.capabilities}
    if requested and requested.strip():
        cleaned_req = requested.strip()
        ok, err = validate_provider_model_id("gemini", cleaned_req)
        if not ok:
            if strict:
                raise ValueError(err or f"Invalid Gemini model: {cleaned_req}")
        else:
            if strict or cleaned_req in allowed or cleaned_req.lower().startswith("gemini"):
                return cleaned_req
    if user_preferred and user_preferred.strip():
        pref = user_preferred.strip()
        ok_pref, err_pref = validate_provider_model_id("gemini", pref)
        if not ok_pref and strict:
            raise ValueError(err_pref or f"Invalid Gemini model: {pref}")
        if ok_pref and (pref in allowed or strict):
            return pref
    default_gem = (settings.gemini_model or "").strip()
    if default_gem and default_gem.lower() not in DEPRECATED_GEMINI_MODELS:
        return default_gem
    return "gemini-3.5-flash-lite"


def get_fallback_models(primary_model: str) -> list[str]:
    """Return ordered active Gemini chat models centered around the primary choice."""
    settings = get_settings()
    chain = [
        primary_model,
        settings.gemini_model,
        "gemini-3.5-flash-lite",
        settings.gemini_fast_model,
        "gemini-4-hydrogen",
        "gemini-3.1-flash-lite",
    ]
    ordered: list[str] = []
    for m in chain:
        if m and m.lower() not in DEPRECATED_GEMINI_MODELS and m not in ordered:
            ordered.append(m)
    return ordered
