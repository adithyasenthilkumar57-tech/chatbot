"""User-controlled long-term memory routes across all 6 memory categories."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_owned_record, get_current_user
from app.database.session import get_db
from app.memory.service import SensitiveMemoryRejectedError, create_memory
from app.models.memory import Memory
from app.models.productivity import Project
from app.models.user import User, UserSettings
from app.schemas.all import MemoryCreate, MemoryOut, MemoryUpdate
from app.services.audit import record_audit


router = APIRouter(prefix="/memories", tags=["memory"])


@router.get("", response_model=list[MemoryOut])
async def list_memories(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Memory).where(Memory.user_id == user.id)
    if category:
        stmt = stmt.where(Memory.category == category)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Memory.title.ilike(pattern), Memory.content.ilike(pattern)))
    rows = (await db.execute(stmt.order_by(Memory.updated_at.desc()).limit(200))).scalars().all()
    return [MemoryOut.model_validate(m) for m in rows]


@router.post("", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
async def create_memory_route(
    payload: MemoryCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Project, payload.project_id, user.id, "Project")
    try:
        mem = await create_memory(
            db,
            user_id=user.id,
            category=payload.category,
            title=payload.title,
            content=payload.content,
            project_id=payload.project_id,
            importance=payload.importance,
            consent_granted=payload.consent_granted,
            source="user",
        )
        return MemoryOut.model_validate(mem)
    except SensitiveMemoryRejectedError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.patch("/{memory_id}", response_model=MemoryOut)
async def update_memory_route(
    memory_id: str,
    payload: MemoryUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = (
        await db.execute(
            select(Memory).where(Memory.id == memory_id, Memory.user_id == user.id)
        )
    ).scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")

    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        setattr(mem, k, v)
    await db.commit()
    await db.refresh(mem)
    return MemoryOut.model_validate(mem)


@router.delete("/{memory_id}")
async def delete_memory_route(
    memory_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    mem = (
        await db.execute(
            select(Memory).where(Memory.id == memory_id, Memory.user_id == user.id)
        )
    ).scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    await db.delete(mem)
    await record_audit(db, user_id=user.id, event_type="memory_deleted", resource_type="memory", resource_id=memory_id)
    await db.commit()
    return {"status": "deleted", "id": memory_id}


@router.post("/pause")
async def toggle_memory_pause(
    paused: bool,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one()
    row.memory_paused = paused
    await record_audit(
        db,
        user_id=user.id,
        event_type="memory_pause_toggled",
        resource_type="user_settings",
        details={"memory_paused": paused},
    )
    await db.commit()
    return {"memory_paused": row.memory_paused}


@router.delete("")
async def clear_all_memories(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(Memory).where(Memory.user_id == user.id))
    await record_audit(db, user_id=user.id, event_type="memories_cleared", resource_type="memory")
    await db.commit()
    return {"status": "cleared"}
