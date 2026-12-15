"""User, UserProfile, and UserSettings relational models."""

from sqlalchemy import Boolean, Float, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    supabase_user_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    profile: Mapped["UserProfile"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    settings: Mapped["UserSettings"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    locale: Mapped[str] = mapped_column(String(24), default="en-US", nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    occupation: Mapped[str | None] = mapped_column(String(120), nullable=True)

    user: Mapped["User"] = relationship(back_populates="profile")


class UserSettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    theme: Mapped[str] = mapped_column(String(16), default="dark", nullable=False)

    # Desktop Companion preferences
    companion_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    companion_always_on_top: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    companion_size: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    companion_position_json: Mapped[dict] = mapped_column(
        JSON, default=lambda: {"x": 48, "y": 48}, nullable=False
    )
    global_shortcut: Mapped[str] = mapped_column(String(64), default="Ctrl+Shift+E", nullable=False)
    startup_launch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pause_companion: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Voice & Permissions
    voice_wake_word_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    voice_language: Mapped[str] = mapped_column(String(24), default="en-US", nullable=False)
    voice_speed: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    mic_permission_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    screen_permission_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Computer Assistance & Memory Controls
    operation_mode: Mapped[str] = mapped_column(String(16), default="observe", nullable=False)
    memory_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Optional User-Provided Encrypted Gemini Key (never returned raw to clients!)
    encrypted_gemini_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    gemini_key_hint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    preferred_model: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Modular Two-Provider Preferences (Groq & Google Gemini; manual user selection)
    ai_provider: Mapped[str] = mapped_column(String(32), default="groq", nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    fallback_provider: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    provider_priority_json: Mapped[list] = mapped_column(
        JSON, default=lambda: ["groq", "gemini"], nullable=False
    )
    default_provider_v2: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    manual_routing_v3: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    groq_models_v4: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    encrypted_groq_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    groq_key_hint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    preferred_groq_model: Mapped[str | None] = mapped_column(String(96), nullable=True)
    ollama_base_url: Mapped[str] = mapped_column(
        String(255), default="http://localhost:11434", nullable=False
    )
    ollama_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    auto_fallback_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    local_llm_base_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    local_llm_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    echo_mode: Mapped[str] = mapped_column(String(32), default="auto", nullable=False)
    camera_privacy_locked: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship(back_populates="settings")

    __table_args__ = (Index("ix_user_settings_user_id", "user_id"),)
