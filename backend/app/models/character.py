"""Character & CharacterPreference relational models."""

from sqlalchemy import Boolean, Float, ForeignKey, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Character(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "characters"

    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    tagline: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    renderer_type: Mapped[str] = mapped_column(String(32), default="vector-rig", nullable=False)
    asset_manifest_path: Mapped[str] = mapped_column(String(255), nullable=False)
    rive_asset_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    default_voice: Mapped[str] = mapped_column(String(64), default="Aoede", nullable=False)
    default_personality: Mapped[str] = mapped_column(String(64), default="playful", nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_prototype_ip: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    licensing_notice: Mapped[str | None] = mapped_column(Text, nullable=True)
    appearance_schema_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    animation_states_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class CharacterPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "character_preferences"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("characters.id", ondelete="CASCADE"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    custom_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    voice_name: Mapped[str] = mapped_column(String(64), default="Aoede", nullable=False)
    speaking_speed: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    language: Mapped[str] = mapped_column(String(24), default="en-US", nullable=False)
    personality_preset: Mapped[str] = mapped_column(String(32), default="friendly", nullable=False)
    custom_personality_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    animation_intensity: Mapped[str] = mapped_column(String(24), default="balanced", nullable=False)
    interaction_style: Mapped[str] = mapped_column(String(32), default="conversational", nullable=False)
    notification_behavior: Mapped[str] = mapped_column(String(32), default="gentle", nullable=False)
    appearance_config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "character_id", name="uq_user_character_pref"),
        Index("ix_char_pref_user_active", "user_id", "is_active"),
    )
