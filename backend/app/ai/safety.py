"""Safety helpers, secret scrubbing, and character animation state inference."""

from google.genai import types
from app.core.logging import redact_secrets


def default_safety_settings() -> list[types.SafetySetting]:
    return [
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
            threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
    ]


def sanitize_assistant_output(text: str) -> str:
    return redact_secrets(text).strip()


def infer_animation_state(response_text: str, had_tool_calls: bool = False, had_error: bool = False) -> str:
    if had_error:
        return "ERROR"
    lower = response_text.lower()
    if had_tool_calls:
        if "approval" in lower or "confirm" in lower:
            return "NOTIFICATION"
        return "WORKING"
    if any(word in lower for word in ("clarify", "which project", "what time", "could you specify", "not sure")):
        return "CONFUSED"
    if any(word in lower for word in ("awesome", "great job", "yay", "completed", "congratulations", "happy to")):
        return "HAPPY"
    if any(word in lower for word in ("whoa", "interesting!", "unexpected", "surprising")):
        return "SURPRISED"
    return "IDLE"
