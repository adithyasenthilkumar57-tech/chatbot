"""Pydantic v2 request and response schemas for ECHO API v1."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth & User ---
class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_\-\.]+$")
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email_or_username: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class SupabaseExchangeRequest(BaseModel):
    access_token: str = Field(min_length=16, max_length=8192)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    display_name: str
    avatar_url: str | None = None
    timezone: str
    locale: str
    bio: str | None = None
    occupation: str | None = None


class UserProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=512)
    timezone: str | None = Field(default=None, max_length=64)
    locale: str | None = Field(default=None, max_length=24)
    bio: str | None = Field(default=None, max_length=1000)
    occupation: str | None = Field(default=None, max_length=120)


class UserSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    theme: str
    companion_enabled: bool
    companion_always_on_top: bool
    companion_size: float
    companion_position_json: dict[str, Any]
    global_shortcut: str
    startup_launch: bool
    pause_companion: bool
    voice_wake_word_enabled: bool
    voice_language: str
    voice_speed: float
    mic_permission_granted: bool
    screen_permission_granted: bool
    operation_mode: str
    memory_paused: bool
    gemini_key_configured: bool = False
    gemini_key_hint: str | None = None
    gemini_key_source: str = "none"
    shared_ai_available: bool = False
    shared_gemini_configured: bool = False
    shared_groq_configured: bool = False
    ai_access_ready: bool = False
    preferred_model: str | None = None
    ai_provider: str = "groq"
    provider_mode: str = "manual"
    fallback_provider: str = "none"
    provider_priority_json: list[str] = ["groq", "gemini"]
    groq_key_configured: bool = False
    groq_key_hint: str | None = None
    groq_key_source: str = "none"
    preferred_groq_model: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str | None = None
    auto_fallback_enabled: bool = False
    local_llm_base_url: str | None = None
    local_llm_model: str | None = None
    echo_mode: str = "auto"
    camera_privacy_locked: bool = True


class UserSettingsUpdate(BaseModel):
    theme: Literal["dark", "light", "system"] | None = None
    companion_enabled: bool | None = None
    companion_always_on_top: bool | None = None
    companion_size: float | None = Field(default=None, ge=0.5, le=2.0)
    companion_position_json: dict[str, Any] | None = None
    global_shortcut: str | None = Field(default=None, max_length=64)
    startup_launch: bool | None = None
    pause_companion: bool | None = None
    voice_wake_word_enabled: bool | None = None
    voice_language: str | None = Field(default=None, max_length=24)
    voice_speed: float | None = Field(default=None, ge=0.5, le=2.0)
    mic_permission_granted: bool | None = None
    screen_permission_granted: bool | None = None
    operation_mode: Literal["observe", "assist", "execute"] | None = None
    memory_paused: bool | None = None
    preferred_model: str | None = Field(default=None, max_length=64)
    ai_provider: Literal["gemini", "groq", "ollama", "local_llm", "custom_finetuned"] | None = None
    provider_mode: Literal["auto", "manual"] | None = None
    fallback_provider: Literal["gemini", "groq", "ollama", "none"] | None = None
    provider_priority_json: list[Literal["gemini", "groq", "ollama"]] | None = None
    preferred_groq_model: str | None = Field(default=None, max_length=96)
    ollama_base_url: str | None = Field(default=None, max_length=255)
    ollama_model: str | None = Field(default=None, max_length=120)
    auto_fallback_enabled: bool | None = None
    local_llm_base_url: str | None = Field(default=None, max_length=255)
    local_llm_model: str | None = Field(default=None, max_length=128)
    echo_mode: Literal[
        "auto", "general", "developer", "system", "study", "research", "productivity", "creative"
    ] | None = None
    camera_privacy_locked: bool | None = None


class GeminiKeyUpdateRequest(BaseModel):
    api_key: str = Field(min_length=10, max_length=256)
    validate_live: bool = True


class GroqKeyUpdateRequest(BaseModel):
    api_key: str = Field(min_length=10, max_length=256)
    validate_live: bool = True


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    username: str
    supabase_user_id: str | None = None
    is_active: bool
    is_admin: bool = False
    created_at: datetime
    profile: UserProfileOut | None = None
    settings: UserSettingsOut | None = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Characters & Studio ---
class CharacterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str
    name: str
    tagline: str
    description: str
    renderer_type: str
    asset_manifest_path: str
    rive_asset_url: str | None = None
    default_voice: str
    default_personality: str
    is_builtin: bool
    is_prototype_ip: bool
    licensing_notice: str | None = None
    appearance_schema_json: dict[str, Any]
    animation_states_json: list[str]


class CharacterPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    character_id: str
    is_active: bool
    custom_name: str | None = None
    voice_name: str
    speaking_speed: float
    language: str
    personality_preset: str
    custom_personality_prompt: str | None = None
    animation_intensity: str
    interaction_style: str
    notification_behavior: str
    appearance_config_json: dict[str, Any]


class CharacterPreferenceUpdate(BaseModel):
    character_id: str | None = None
    is_active: bool | None = None
    custom_name: str | None = Field(default=None, max_length=100)
    voice_name: str | None = Field(default=None, max_length=64)
    speaking_speed: float | None = Field(default=None, ge=0.5, le=2.0)
    language: str | None = Field(default=None, max_length=24)
    personality_preset: Literal[
        "friendly", "professional", "playful", "calm", "creative", "technical"
    ] | None = None
    custom_personality_prompt: str | None = Field(default=None, max_length=2000)
    animation_intensity: Literal["calm", "balanced", "expressive"] | None = None
    interaction_style: Literal["conversational", "concise", "proactive"] | None = None
    notification_behavior: Literal["gentle", "standard", "quiet"] | None = None
    appearance_config_json: dict[str, Any] | None = None


# --- Chat & Conversations ---
class ConversationCreate(BaseModel):
    title: str | None = Field(default="New Conversation", max_length=200)
    project_id: str | None = None
    character_id: str | None = None
    surface: Literal["workspace", "mini", "floating", "voice"] = "workspace"


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    project_id: str | None = None
    character_id: str | None = None
    surface: str
    is_archived: bool
    last_message_at: datetime
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    conversation_id: str
    role: str
    content: str
    model_used: str | None = None
    animation_state: str | None = None
    metadata_json: dict[str, Any]
    token_count: int
    created_at: datetime


class ChatSendRequest(BaseModel):
    content: str = Field(min_length=1, max_length=24000)
    surface: Literal["workspace", "mini", "floating", "voice"] = "workspace"
    provider: Literal["auto", "gemini", "groq", "ollama", "local_llm", "custom_finetuned"] | None = None
    model: str | None = Field(default=None, max_length=96)
    attachment_ids: list[str] = Field(default_factory=list)
    project_id: str | None = None
    include_memory: bool = True
    web_search: bool = False


class DirectChatRequest(ChatSendRequest):
    conversation_id: str | None = None


class ConversationUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class EditMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=24000)
    provider: Literal["auto", "gemini", "groq", "ollama", "local_llm", "custom_finetuned"] | None = None
    model: str | None = Field(default=None, max_length=96)
    web_search: bool = False


class RegenerateRequest(BaseModel):
    provider: Literal["auto", "gemini", "groq", "ollama", "local_llm", "custom_finetuned"] | None = None
    model: str | None = Field(default=None, max_length=96)
    web_search: bool = False


class AiConnectionTestRequest(BaseModel):
    provider: Literal["gemini", "groq", "ollama", "local_llm"]
    api_key: str | None = Field(default=None, max_length=256)
    base_url: str | None = Field(default=None, max_length=255)


class FeedbackCreate(BaseModel):
    message_id: str | None = None
    rating: int = Field(ge=-1, le=5)
    category: str = Field(default="quality", max_length=48)
    comment: str | None = Field(default=None, max_length=1000)


# --- Memory ---
MemoryCategory = Literal[
    "conversation", "preference", "profile", "project", "task", "custom_instruction"
]


class MemoryCreate(BaseModel):
    category: MemoryCategory
    title: str = Field(min_length=1, max_length=180)
    content: str = Field(min_length=1, max_length=4000)
    project_id: str | None = None
    importance: float = Field(default=0.7, ge=0.0, le=1.0)
    consent_granted: bool = True


class MemoryUpdate(BaseModel):
    category: MemoryCategory | None = None
    title: str | None = Field(default=None, min_length=1, max_length=180)
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    importance: float | None = Field(default=None, ge=0.0, le=1.0)
    is_paused: bool | None = None
    consent_granted: bool | None = None


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    category: str
    title: str
    content: str
    project_id: str | None = None
    importance: float
    consent_granted: bool
    is_paused: bool
    source: str
    last_accessed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# --- Tasks, Reminders & Projects ---
class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    color: str = Field(default="#8b5cf6", max_length=24)
    context_summary: str | None = Field(default=None, max_length=4000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: Literal["active", "paused", "completed", "archived"] | None = None
    color: str | None = Field(default=None, max_length=24)
    context_summary: str | None = Field(default=None, max_length=4000)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: str | None = None
    status: str
    color: str
    context_summary: str | None = None
    created_at: datetime
    updated_at: datetime


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    category: str = Field(default="general", max_length=64)
    project_id: str | None = None
    due_at: datetime | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    status: Literal["todo", "in_progress", "completed", "cancelled"] | None = None
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    category: str | None = Field(default=None, max_length=64)
    project_id: str | None = None
    due_at: datetime | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str | None = None
    title: str
    description: str | None = None
    status: str
    priority: str
    category: str
    due_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReminderCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    message: str | None = Field(default=None, max_length=1000)
    remind_at: datetime
    task_id: str | None = None
    confirmed_by_user: bool = False
    channel: Literal["desktop", "workspace", "voice"] = "desktop"


class ReminderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    remind_at: datetime | None = None
    status: Literal[
        "pending_confirmation", "scheduled", "triggered", "dismissed", "cancelled"
    ] | None = None
    confirmed_by_user: bool | None = None


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    task_id: str | None = None
    title: str
    message: str | None = None
    remind_at: datetime
    status: str
    confirmed_by_user: bool
    channel: str
    created_at: datetime


# --- Permissions, Tools, Approvals & Audit ---
class PermissionUpdate(BaseModel):
    scope: str = Field(min_length=2, max_length=64)
    granted: bool


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    scope: str
    granted: bool
    mode_required: str
    updated_at: datetime


class ToolProposeRequest(BaseModel):
    tool_name: str = Field(min_length=2, max_length=96)
    arguments: dict[str, Any] = Field(default_factory=dict)
    conversation_id: str | None = None


class ActionDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class ActionApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    tool_execution_id: str
    action_type: str
    risk_level: str
    summary: str
    details_json: dict[str, Any]
    decision: str
    decided_at: datetime | None = None
    created_at: datetime


class ToolExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    conversation_id: str | None = None
    tool_name: str
    operation_mode: str
    arguments_json: dict[str, Any]
    status: str
    result_json: dict[str, Any] | None = None
    error_message: str | None = None
    executed_at: datetime | None = None
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    actor_type: str
    event_type: str
    resource_type: str
    resource_id: str | None = None
    status: str
    details_json: dict[str, Any]
    created_at: datetime


# --- Vision / Screen Understanding ---
class ScreenAnalyzeRequest(BaseModel):
    image_base64: str = Field(min_length=32)
    mime_type: Literal["image/png", "image/jpeg", "image/webp"] = "image/png"
    prompt: str = Field(
        default="Explain what I am looking at, highlight key details, and suggest helpful next actions.",
        max_length=4000,
    )
    conversation_id: str | None = None
    capture_source: str = Field(default="screen_share", max_length=64)


# --- Voice ---
class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice_name: str | None = Field(default=None, max_length=64)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    language: str = Field(default="en-US", max_length=24)


# --- Local / Modular LLM ---
class LocalLlmTestRequest(BaseModel):
    base_url: str = Field(min_length=4, max_length=255)


# --- System Controls ---
class VolumeAdjustRequest(BaseModel):
    action: Literal["up", "down", "mute"] = "up"
    steps: int = Field(default=4, ge=1, le=25)


class BrightnessAdjustRequest(BaseModel):
    percent: int = Field(ge=10, le=100)


# --- Autonomous Agent ---
class AgentRunCreateRequest(BaseModel):
    goal: str = Field(min_length=2, max_length=2000)
    mode: Literal[
        "auto", "general", "developer", "system", "study", "research", "productivity", "creative"
    ] = "auto"
    conversation_id: str | None = None
    auto_execute: bool = True


class AgentStepDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


# --- Knowledge Base & RAG ---
class KnowledgeSheetSyncRequest(BaseModel):
    sheet_url_or_id: str = Field(min_length=6, max_length=512)
    name: str | None = Field(default=None, max_length=160)
    category: str = Field(default="google_sheet", max_length=48)
    gid: str = Field(default="0", max_length=24)
    auto_sync: bool = True


class KnowledgeTextIngestRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=5, max_length=100000)
    source_type: Literal["csv", "document"] = "document"
    category: str = Field(default="dataset", max_length=48)
