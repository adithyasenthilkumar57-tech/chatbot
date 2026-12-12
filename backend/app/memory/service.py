"""User-controlled long-term memory service across 6 isolated categories."""

from datetime import datetime, timezone
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import contains_sensitive_secret
from app.models.memory import Memory
from app.models.user import UserSettings
from app.services.audit import record_audit


MEMORY_CATEGORIES = {
    "conversation",
    "preference",
    "profile",
    "project",
    "task",
    "custom_instruction",
}


class SensitiveMemoryRejectedError(ValueError):
    """Raised when an attempt is made to store passwords, keys, or secrets in assistant memory."""


async def create_memory(
    db: AsyncSession,
    *,
    user_id: str,
    category: str,
    title: str,
    content: str,
    project_id: str | None = None,
    importance: float = 0.7,
    consent_granted: bool = True,
    source: str = "user",
) -> Memory:
    if category not in MEMORY_CATEGORIES:
        raise ValueError(f"Unsupported memory category: {category}")
    if contains_sensitive_secret(title) or contains_sensitive_secret(content):
        await record_audit(
            db,
            user_id=user_id,
            event_type="memory_secret_blocked",
            resource_type="memory",
            status="blocked",
            details={"category": category, "reason": "sensitive_pattern_detected"},
        )
        await db.commit()
        raise SensitiveMemoryRejectedError(
            "Sensitive secrets (passwords, API keys, tokens, private keys) cannot be stored in assistant memory."
        )

    mem = Memory(
        user_id=user_id,
        project_id=project_id,
        category=category,
        title=title.strip(),
        content=content.strip(),
        importance=max(0.0, min(1.0, importance)),
        consent_granted=consent_granted,
        is_paused=False,
        source=source,
    )
    db.add(mem)
    await db.flush()
    await record_audit(
        db,
        user_id=user_id,
        event_type="memory_created",
        resource_type="memory",
        resource_id=mem.id,
        details={"category": category, "source": source, "consent_granted": consent_granted},
    )
    await db.commit()
    await db.refresh(mem)
    return mem


async def retrieve_relevant_memories(
    db: AsyncSession,
    *,
    user_id: str,
    query: str,
    project_id: str | None = None,
    limit: int = 8,
) -> list[Memory]:
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()
    if settings_row and settings_row.memory_paused:
        return []

    stmt = select(Memory).where(
        and_(
            Memory.user_id == user_id,
            Memory.consent_granted.is_(True),
            Memory.is_paused.is_(False),
        )
    )
    if project_id:
        stmt = stmt.where(or_(Memory.project_id == project_id, Memory.project_id.is_(None)))

    rows = (await db.execute(stmt.order_by(Memory.importance.desc(), Memory.updated_at.desc()).limit(60))).scalars().all()
    if not rows:
        return []

    terms = {t.lower() for t in query.split() if len(t) > 2}
    scored: list[tuple[float, Memory]] = []
    for m in rows:
        hay = f"{m.title} {m.content} {m.category}".lower()
        overlap = sum(1 for t in terms if t in hay)
        category_boost = 0.4 if m.category in {"custom_instruction", "preference", "profile"} else 0.0
        project_boost = 0.5 if project_id and m.project_id == project_id else 0.0
        score = m.importance + category_boost + project_boost + (overlap * 0.35)
        scored.append((score, m))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected = [m for _, m in scored[:limit]]

    now = datetime.now(timezone.utc)
    for m in selected:
        m.last_accessed_at = now
    await db.flush()
    return selected
