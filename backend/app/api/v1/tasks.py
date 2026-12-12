"""Tasks, Reminders (with explicit confirmation), and Daily Summary endpoints."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_owned_record, get_current_user
from app.database.session import get_db
from app.models.productivity import Project, Reminder, Task
from app.models.user import User
from app.schemas.all import (
    ReminderCreate,
    ReminderOut,
    ReminderUpdate,
    TaskCreate,
    TaskOut,
    TaskUpdate,
)


router = APIRouter(tags=["productivity"])


def _normalize_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.get("/tasks", response_model=list[TaskOut])
async def list_tasks(
    status_filter: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Task).where(Task.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    rows = (
        await db.execute(stmt.order_by(Task.due_at.asc().nulls_last(), Task.created_at.desc()))
    ).scalars().all()
    return [TaskOut.model_validate(t) for t in rows]


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Project, payload.project_id, user.id, "Project")
    task = Task(
        user_id=user.id,
        project_id=payload.project_id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        category=payload.category,
        due_at=_normalize_utc(payload.due_at),
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return TaskOut.model_validate(task)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: str,
    payload: TaskUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = (
        await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    updates = payload.model_dump(exclude_none=True)
    if "due_at" in updates:
        updates["due_at"] = _normalize_utc(updates["due_at"])
    for k, v in updates.items():
        setattr(task, k, v)
    if updates.get("status") == "completed" and task.completed_at is None:
        task.completed_at = datetime.now(timezone.utc)
    elif updates.get("status") in {"todo", "in_progress"}:
        task.completed_at = None
    await db.commit()
    await db.refresh(task)
    return TaskOut.model_validate(task)


@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = (
        await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    await db.delete(task)
    await db.commit()
    return {"status": "deleted", "id": task_id}


@router.get("/tasks/daily-summary")
async def daily_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tasks = (await db.execute(select(Task).where(Task.user_id == user.id))).scalars().all()
    reminders = (await db.execute(select(Reminder).where(Reminder.user_id == user.id))).scalars().all()
    open_tasks = [t for t in tasks if t.status in {"todo", "in_progress"}]
    completed_tasks = [t for t in tasks if t.status == "completed"]
    urgent = [t for t in open_tasks if t.priority in {"high", "urgent"}]
    upcoming_reminders = [r for r in reminders if r.status in {"scheduled", "pending_confirmation"}]
    return {
        "open_count": len(open_tasks),
        "completed_count": len(completed_tasks),
        "urgent_count": len(urgent),
        "upcoming_reminders": len(upcoming_reminders),
        "top_priorities": [TaskOut.model_validate(t).model_dump() for t in open_tasks[:5]],
    }


@router.get("/reminders", response_model=list[ReminderOut])
async def list_reminders(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(Reminder).where(Reminder.user_id == user.id).order_by(Reminder.remind_at.asc())
        )
    ).scalars().all()
    return [ReminderOut.model_validate(r) for r in rows]


@router.post("/reminders", response_model=ReminderOut, status_code=status.HTTP_201_CREATED)
async def create_reminder(
    payload: ReminderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Task, payload.task_id, user.id, "Task")
    rem = Reminder(
        user_id=user.id,
        task_id=payload.task_id,
        title=payload.title.strip(),
        message=payload.message,
        remind_at=_normalize_utc(payload.remind_at),
        confirmed_by_user=payload.confirmed_by_user,
        status="scheduled" if payload.confirmed_by_user else "pending_confirmation",
        channel=payload.channel,
    )
    db.add(rem)
    await db.commit()
    await db.refresh(rem)
    return ReminderOut.model_validate(rem)


@router.post("/reminders/{reminder_id}/confirm", response_model=ReminderOut)
async def confirm_reminder(
    reminder_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rem = (
        await db.execute(
            select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id)
        )
    ).scalar_one_or_none()
    if rem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    rem.confirmed_by_user = True
    rem.status = "scheduled"
    await db.commit()
    await db.refresh(rem)
    return ReminderOut.model_validate(rem)


@router.patch("/reminders/{reminder_id}", response_model=ReminderOut)
async def update_reminder(
    reminder_id: str,
    payload: ReminderUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rem = (
        await db.execute(
            select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id)
        )
    ).scalar_one_or_none()
    if rem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        if k == "remind_at":
            v = _normalize_utc(v)
        setattr(rem, k, v)
    await db.commit()
    await db.refresh(rem)
    return ReminderOut.model_validate(rem)
