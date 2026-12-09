"""Database seeding for built-in characters, default permissions, and user onboarding."""

import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ROOT_DIR
from app.models.character import Character, CharacterPreference
from app.models.governance import Integration, Permission
from app.models.user import User, UserProfile, UserSettings


ALL_ANIMATION_STATES = [
    "IDLE",
    "LISTENING",
    "THINKING",
    "SPEAKING",
    "HAPPY",
    "CONFUSED",
    "SURPRISED",
    "WORKING",
    "NOTIFICATION",
    "SLEEPING",
    "ERROR",
]

DEFAULT_PERMISSIONS = [
    ("mic", False, "observe"),
    ("screen", False, "observe"),
    ("files_read", True, "observe"),
    ("files_write", False, "execute"),
    ("app_launch", False, "execute"),
    ("browser_assist", False, "assist"),
    ("reminders", True, "assist"),
    ("terminal_commands", False, "execute"),
]


async def seed_builtin_characters(db: AsyncSession) -> list[Character]:
    manifest_path = ROOT_DIR / "assets" / "characters" / "manifest.json"
    if not manifest_path.exists():
        manifest_path = Path(__file__).resolve().parents[1] / "characters_manifest.json"
    if not manifest_path.exists():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    characters: list[Character] = []

    for item in manifest.get("characters", []):
        existing = (
            await db.execute(select(Character).where(Character.slug == item["slug"]))
        ).scalar_one_or_none()

        if existing is None:
            char = Character(
                slug=item["slug"],
                name=item["name"],
                tagline=item["tagline"],
                description=item["description"],
                renderer_type=item.get("rendererType", "vector-rig"),
                asset_manifest_path=f"assets/characters/manifest.json#{item['slug']}",
                rive_asset_url=item.get("riveAssetUrl"),
                default_voice=item.get("defaultVoice", "Aoede"),
                default_personality=item.get("defaultPersonality", "friendly"),
                is_builtin=item.get("isBuiltin", True),
                is_prototype_ip=item.get("isPrototypeIp", False),
                licensing_notice=item.get("licensingNotice"),
                appearance_schema_json={
                    "palette": item.get("palette", {}),
                    "fields": item.get("appearanceSchema", {}),
                },
                animation_states_json=ALL_ANIMATION_STATES,
            )
            db.add(char)
            await db.flush()
            characters.append(char)
        else:
            characters.append(existing)

    await db.commit()
    return characters


async def bootstrap_user_defaults(db: AsyncSession, user: User, display_name: str) -> None:
    """Provision profile, settings, character preferences, least-privilege permissions, and integrations."""
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    if profile is None:
        db.add(UserProfile(user_id=user.id, display_name=display_name))

    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    ).scalar_one_or_none()
    if settings_row is None:
        db.add(UserSettings(user_id=user.id))

    characters = await seed_builtin_characters(db)
    if characters:
        # Activate Anya prototype first as requested for private prototype, keeping all interchangeable
        existing_prefs = (
            await db.execute(
                select(CharacterPreference).where(CharacterPreference.user_id == user.id)
            )
        ).scalars().all()
        if not existing_prefs:
            for idx, char in enumerate(characters):
                db.add(
                    CharacterPreference(
                        user_id=user.id,
                        character_id=char.id,
                        is_active=(char.slug == "anya-forger" or (idx == 0 and all(c.slug != "anya-forger" for c in characters))),
                        custom_name=char.name.replace(" (Prototype)", ""),
                        voice_name=char.default_voice,
                        speaking_speed=1.0,
                        language="en-US",
                        personality_preset=char.default_personality,
                        animation_intensity="balanced",
                        interaction_style="conversational",
                        notification_behavior="gentle",
                        appearance_config_json={
                            field: meta.get("default")
                            for field, meta in (char.appearance_schema_json.get("fields") or {}).items()
                        },
                    )
                )

    for scope, granted, mode_required in DEFAULT_PERMISSIONS:
        perm = (
            await db.execute(
                select(Permission).where(
                    Permission.user_id == user.id, Permission.scope == scope
                )
            )
        ).scalar_one_or_none()
        if perm is None:
            db.add(
                Permission(
                    user_id=user.id,
                    scope=scope,
                    granted=granted,
                    mode_required=mode_required,
                )
            )

    default_integrations = [
        ("gemini", "Google Gemini API", "requires_config", ["chat", "streaming", "multimodal", "live_voice", "tts", "stt", "function_calling"]),
        ("desktop_companion", "ECHO Tauri Desktop Bridge", "connected", ["floating_window", "always_on_top", "tray", "global_shortcut"]),
        ("workspace_files", "Sandboxed Workspace Files", "connected", ["read", "write_with_approval", "project_context"]),
        ("web_browser", "Browser Assistance", "disconnected", ["open_allowlisted_url"]),
    ]
    for provider, display, status_val, caps in default_integrations:
        row = (
            await db.execute(
                select(Integration).where(
                    Integration.user_id == user.id, Integration.provider == provider
                )
            )
        ).scalar_one_or_none()
        if row is None:
            db.add(
                Integration(
                    user_id=user.id,
                    provider=provider,
                    display_name=display,
                    status=status_val,
                    capabilities_json=caps,
                )
            )

    await db.commit()
