"""ECHO's 7 operational modes with automatic intent detection."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EchoModeSpec:
    id: str
    label: str
    description: str
    system_guidance: str


ECHO_MODES: dict[str, EchoModeSpec] = {
    "general": EchoModeSpec(
        id="general",
        label="General Mode",
        description="Natural everyday conversation and companion assistance.",
        system_guidance="Balance warmth, clarity, and practical guidance for everyday life.",
    ),
    "developer": EchoModeSpec(
        id="developer",
        label="Developer Mode",
        description="Programming, debugging, architecture, terminals, and IDE workflows.",
        system_guidance=(
            "Think like a principal software engineer. Give exact technical reasoning, "
            "architectural trade-offs, reproducible commands, and safe coding guidance."
        ),
    ),
    "system": EchoModeSpec(
        id="system",
        label="System Mode",
        description="Windows system health, applications, windows, and controlled computer actions.",
        system_guidance=(
            "Focus on authorized computer operations, hardware telemetry, window/app orchestration, "
            "and strictly verify every executed operation before claiming success."
        ),
    ),
    "study": EchoModeSpec(
        id="study",
        label="Study Mode",
        description="Deep learning explanations, step-by-step tutoring, and exam prep.",
        system_guidance=(
            "Teach clearly from first principles, break down intuition before formulas, "
            "check understanding, and offer concise practice questions when helpful."
        ),
    ),
    "research": EchoModeSpec(
        id="research",
        label="Research Mode",
        description="Document synthesis, RAG knowledge base lookups, and structured summaries.",
        system_guidance=(
            "Synthesize evidence rigorously, cite knowledge base or document sources explicitly, "
            "and distinguish verified facts from hypotheses."
        ),
    ),
    "productivity": EchoModeSpec(
        id="productivity",
        label="Productivity Mode",
        description="Task management, prioritization, schedules, reminders, and workflows.",
        system_guidance=(
            "Focus on actionable priorities, clear time estimates, task decomposition, "
            "and always confirm missing date/time details before scheduling reminders."
        ),
    ),
    "creative": EchoModeSpec(
        id="creative",
        label="Creative Mode",
        description="Writing, ideation, storytelling, naming, and visual brainstorming.",
        system_guidance=(
            "Offer vivid, original ideas, varied angles, and expressive prose tailored to the user's voice."
        ),
    ),
}


def detect_echo_mode(configured_mode: str | None, user_text: str) -> str:
    """Resolve explicit mode or automatically classify intent when set to 'auto'."""
    if configured_mode and configured_mode in ECHO_MODES:
        return configured_mode

    low = user_text.lower()
    if any(k in low for k in ("bug", "stack trace", "typescript", "python", "react", "api", "git", "code", "refactor", "antigravity", "vscode")):
        return "developer"
    if any(k in low for k in ("cpu", "ram", "battery", "disk", "volume", "brightness", "open ", "window", "launch ", "folder", "pdf")):
        return "system"
    if any(k in low for k in ("remind", "task", "todo", "deadline", "schedule", "prioritize", "plan my day")):
        return "productivity"
    if any(k in low for k in ("explain like", "study", "quiz", "exam", "teach me", "derive", "concept")):
        return "study"
    if any(k in low for k in ("summarize", "paper", "sheet", "dataset", "research", "compare", "knowledge")):
        return "research"
    if any(k in low for k in ("brainstorm", "story", "poem", "script", "tagline", "design idea")):
        return "creative"
    return "general"
