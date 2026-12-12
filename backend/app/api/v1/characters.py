"""Character catalog, asset manifests, and per-user Character Studio configuration endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompt_manager import PERSONALITY_PRESETS
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.character import Character, CharacterPreference
from app.models.user import User
from app.schemas.all import CharacterOut, CharacterPreferenceOut, CharacterPreferenceUpdate
from app.services.seed import seed_builtin_characters


router = APIRouter(prefix="/characters", tags=["characters"])


@router.get("", response_model=list[CharacterOut])
async def list_characters(db: AsyncSession = Depends(get_db)):
    chars = (await db.execute(select(Character).order_by(Character.created_at.asc()))).scalars().all()
    if not chars:
        chars = await seed_builtin_characters(db)
    return [CharacterOut.model_validate(c) for c in chars]


@router.get("/personalities")
async def list_personality_presets():
    return {
        "presets": [
            {"id": k, "label": k.title(), "description": v}
            for k, v in PERSONALITY_PRESETS.items()
        ]
    }


@router.get("/preferences", response_model=list[CharacterPreferenceOut])
async def list_preferences(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    prefs = (
        await db.execute(
            select(CharacterPreference).where(CharacterPreference.user_id == user.id)
        )
    ).scalars().all()
    return [CharacterPreferenceOut.model_validate(p) for p in prefs]


@router.patch("/preferences", response_model=CharacterPreferenceOut)
async def update_active_character_preference(
    payload: CharacterPreferenceUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    target_char_id = payload.character_id
    if target_char_id:
        pref = (
            await db.execute(
                select(CharacterPreference).where(
                    CharacterPreference.user_id == user.id,
                    CharacterPreference.character_id == target_char_id,
                )
            )
        ).scalars().first()
    else:
        pref = (
            await db.execute(
                select(CharacterPreference)
                .where(
                    CharacterPreference.user_id == user.id,
                    CharacterPreference.is_active.is_(True),
                )
                .order_by(CharacterPreference.updated_at.desc())
                .limit(1)
            )
        ).scalars().first()

    created_new = False
    if pref is None:
        if not target_char_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active character found.")
        char = (await db.execute(select(Character).where(Character.id == target_char_id))).scalars().first()
        if char is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Character not found.")
        pref = CharacterPreference(user_id=user.id, character_id=char.id, is_active=True)
        db.add(pref)
        await db.flush()
        created_new = True

    for field, val in payload.model_dump(exclude_none=True, exclude={"character_id"}).items():
        setattr(pref, field, val)

    if payload.is_active or (created_new and payload.is_active is not False):
        pref.is_active = True
        all_prefs = (
            await db.execute(
                select(CharacterPreference).where(CharacterPreference.user_id == user.id)
            )
        ).scalars().all()
        for p in all_prefs:
            p.is_active = p.id == pref.id

    await db.commit()
    await db.refresh(pref)
    return CharacterPreferenceOut.model_validate(pref)


@router.post("/{character_id}/activate", response_model=CharacterPreferenceOut)
async def activate_character(
    character_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    char = (await db.execute(select(Character).where(Character.id == character_id))).scalar_one_or_none()
    if char is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Character not found.")

    prefs = (
        await db.execute(
            select(CharacterPreference).where(CharacterPreference.user_id == user.id)
        )
    ).scalars().all()
    target_pref = None
    for p in prefs:
        if p.character_id == character_id:
            p.is_active = True
            target_pref = p
        else:
            p.is_active = False

    if target_pref is None:
        target_pref = CharacterPreference(
            user_id=user.id,
            character_id=char.id,
            is_active=True,
            custom_name=char.name.replace(" (Prototype)", ""),
            voice_name=char.default_voice,
            personality_preset=char.default_personality,
        )
        db.add(target_pref)

    await db.commit()
    await db.refresh(target_pref)
    return CharacterPreferenceOut.model_validate(target_pref)
