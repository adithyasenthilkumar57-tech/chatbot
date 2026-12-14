"""Configurable Gemini model catalog & resilient fallback helpers."""

from dataclasses import dataclass
from app.core.config import get_settings


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    tier: str
    capabilities: tuple[str, ...]
    recommended_for: str


def get_supported_models() -> list[ModelSpec]:
    s = get_settings()
    candidates = [
        ModelSpec(
            id=s.gemini_model,
            label=f"{s.gemini_model} (Configured Default)",
            tier="balanced",
            capabilities=("text", "multimodal", "streaming", "tools", "structured"),
            recommended_for="Default ECHO companion intelligence, multimodal vision, and tools",
        ),
        ModelSpec(
            id="gemini-3.6-flash",
            label="Gemini 3.6 Flash",
            tier="balanced",
            capabilities=("text", "multimodal", "streaming", "tools", "structured"),
            recommended_for="Reliable fast streaming, vision, and tool calling",
        ),
        ModelSpec(
            id="gemini-3.5-flash",
            label="Gemini 3.5 Flash",
            tier="fast",
            capabilities=("text", "multimodal", "streaming", "tools", "structured"),
            recommended_for="Fast responses and multimodal audio/image understanding",
        ),
        ModelSpec(
            id="gemini-3.5-flash-lite",
            label="Gemini 3.5 Flash-Lite",
            tier="lite",
            capabilities=("text", "streaming", "structured"),
            recommended_for="Ultra-low-latency replies and high-throughput checks",
        ),
        ModelSpec(
            id="gemini-2.5-flash-lite",
            label="Gemini 2.5 Flash-Lite",
            tier="lite",
            capabilities=("text", "streaming", "structured"),
            recommended_for="Legacy-compatible fast flash-lite tier",
        ),
        ModelSpec(
            id="gemini-4-hydrogen",
            label="Gemini 4 Hydrogen",
            tier="flagship",
            capabilities=("text", "multimodal", "streaming", "tools", "structured"),
            recommended_for="Balanced Gemini 4 agentic workflows",
        ),
        ModelSpec(
            id="gemini-3.8-flash",
            label="Gemini 3.8 Flash",
            tier="fast",
            capabilities=("text", "multimodal", "streaming", "tools", "structured"),
            recommended_for="Low-latency mini assistant and agentic tasks",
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
    "robotics",
    "whisper",
    "guard",
    "orpheus",
    "playai",
    "safeguard",
)


def validate_provider_model_id(provider: str, model_id: str | None) -> tuple[bool, str | None]:
    """Validate that an explicit model ID belongs to the target provider's chat catalog."""
    if model_id is None or not model_id.strip():
        return True, None
    cleaned = model_id.strip()
    if len(cleaned) > 96 or any(ch.isspace() for ch in cleaned):
        return False, "Model ID must not contain whitespace or exceed 96 characters."

    low = cleaned.lower()
    if any(tok in low for tok in _NON_CHAT_MODEL_TOKENS):
        return (
            False,
            f"Model '{cleaned}' is not a text chat model. Please choose a supported {provider.upper()} chat model.",
        )

    if provider == "groq":
        if low.startswith("gemini"):
            return (
                False,
                f"Model '{cleaned}' belongs to Google Gemini, not Groq. Select a Groq model such as llama-3.3-70b-versatile.",
            )
        return True, None

    if provider == "gemini":
        if low.startswith(_NON_GEMINI_CHAT_PREFIXES) or not low.startswith("gemini"):
            return (
                False,
                f"Model '{cleaned}' is not a valid Google Gemini chat model. Choose a Gemini model such as gemini-3.6-flash or gemini-4-hydrogen.",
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
        ok_pref, _ = validate_provider_model_id("gemini", pref)
        if ok_pref and (pref in allowed or strict):
            return pref
    return settings.gemini_model


def get_fallback_models(primary_model: str) -> list[str]:
    """Return ordered fallback models when primary hits transient 503/429 limits."""
    settings = get_settings()
    chain = [
        primary_model,
        settings.gemini_model,
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        settings.gemini_fast_model,
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
    ]
    ordered: list[str] = []
    for m in chain:
        if m and m not in ordered:
            ordered.append(m)
    return ordered
