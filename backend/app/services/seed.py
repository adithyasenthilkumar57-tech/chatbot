"""Database seeding for built-in characters, default permissions, and user onboarding."""

import json
from pathlib import Path
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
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
    "EXECUTING",
    "WORKING",
    "HAPPY",
    "EXCITED",
    "CURIOUS",
    "CONFUSED",
    "SURPRISED",
    "SERIOUS",
    "FOCUSED",
    "SAD",
    "LAUGHING",
    "NOTIFICATION",
    "SLEEPING",
    "SLEEPY",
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


async def seed_builtin_characters(db: AsyncSession, *, commit: bool = True) -> list[Character]:
    manifest_path = ROOT_DIR / "assets" / "characters" / "manifest.json"
    if not manifest_path.exists():
        manifest_path = Path(__file__).resolve().parents[1] / "characters_manifest.json"
    if not manifest_path.exists():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_items = manifest.get("characters", [])
    allowed_slugs = {item["slug"] for item in manifest_items}
    characters: list[Character] = []

    for item in manifest_items:
        existing = (
            await db.execute(select(Character).where(Character.slug == item["slug"]))
        ).scalar_one_or_none()

        schema_payload = {
            "palette": item.get("palette", {}),
            "fields": item.get("appearanceSchema", {}),
            "referenceImage": item.get("referenceImage", "/characters/echo-reference.jpg"),
        }
        if existing is None:
            char = Character(
                slug=item["slug"],
                name=item["name"],
                tagline=item["tagline"],
                description=item["description"],
                renderer_type=item.get("rendererType", "three"),
                asset_manifest_path=f"assets/characters/manifest.json#{item['slug']}",
                rive_asset_url=item.get("riveAssetUrl"),
                default_voice=item.get("defaultVoice", "Fenrir"),
                default_personality=item.get("defaultPersonality", "friendly"),
                is_builtin=item.get("isBuiltin", True),
                is_prototype_ip=False,
                licensing_notice=item.get("licensingNotice"),
                appearance_schema_json=schema_payload,
                animation_states_json=ALL_ANIMATION_STATES,
            )
            try:
                async with db.begin_nested():
                    db.add(char)
                    await db.flush()
                characters.append(char)
            except IntegrityError:
                existing = (
                    await db.execute(select(Character).where(Character.slug == item["slug"]))
                ).scalar_one_or_none()
                if existing is not None:
                    characters.append(existing)
        else:
            existing.name = item["name"]
            existing.tagline = item["tagline"]
            existing.description = item["description"]
            existing.renderer_type = item.get("rendererType", "three")
            existing.default_voice = item.get("defaultVoice", "Fenrir")
            existing.is_prototype_ip = False
            existing.licensing_notice = item.get("licensingNotice")
            existing.appearance_schema_json = schema_payload
            existing.animation_states_json = ALL_ANIMATION_STATES
            characters.append(existing)

    # Migrate and remove any obsolete legacy female / prototype character entries
    primary_echo = next((c for c in characters if c.slug == "echo"), characters[0] if characters else None)
    obsolete_chars = (
        await db.execute(
            select(Character).where(
                Character.is_builtin.is_(True),
                Character.slug.notin_(list(allowed_slugs)),
            )
        )
    ).scalars().all()
    if obsolete_chars:
        obsolete_ids = [oc.id for oc in obsolete_chars]
        if primary_echo is not None:
            existing_user_echo = {
                row.user_id: row
                for row in (
                    await db.execute(
                        select(CharacterPreference).where(
                            CharacterPreference.character_id == primary_echo.id
                        )
                    )
                ).scalars().all()
            }
            prefs_to_migrate = (
                await db.execute(
                    select(CharacterPreference)
                    .where(CharacterPreference.character_id.in_(obsolete_ids))
                    .order_by(CharacterPreference.is_active.desc())
                )
            ).scalars().all()
            for pref in prefs_to_migrate:
                existing_echo_pref = existing_user_echo.get(pref.user_id)
                if existing_echo_pref is not None:
                    if pref.is_active:
                        existing_echo_pref.is_active = True
                    await db.delete(pref)
                else:
                    pref.character_id = primary_echo.id
                    if (pref.custom_name or "") in {"", "Anya", "Anya (Prototype)", "Lumina", "Atlas", "Aria 3D"}:
                        pref.custom_name = "ECHO"
                    if pref.voice_name == "Aoede":
                        pref.voice_name = "Fenrir"
                    existing_user_echo[pref.user_id] = pref
            await db.flush()
        await db.execute(delete(Character).where(Character.id.in_(obsolete_ids)))

    if commit:
        await db.commit()
    else:
        await db.flush()
    return characters


async def bootstrap_user_defaults(
    db: AsyncSession, user: User, display_name: str, *, commit: bool = True
) -> None:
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

    characters = await seed_builtin_characters(db, commit=False)
    if characters:
        # Activate official male ECHO companion by default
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
                        is_active=(char.slug == "echo" or idx == 0),
                        custom_name=char.name,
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

    if commit:
        await db.commit()
    else:
        await db.flush()
