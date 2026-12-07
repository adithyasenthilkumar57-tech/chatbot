"""Context assembler combining character state, user profile, active projects, tasks, and consented memories."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.memory.service import retrieve_relevant_memories
from app.models.character import Character, CharacterPreference
from app.models.productivity import Project, Task
from app.models.user import User, UserProfile, UserSettings


async def assemble_user_context(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    project_id: str | None = None,
    include_memory: bool = True,
) -> dict:
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    ).scalar_one_or_none()

    pref = (
        await db.execute(
            select(CharacterPreference).where(
                CharacterPreference.user_id == user.id,
                CharacterPreference.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    char = None
    if pref:
        char = (
            await db.execute(select(Character).where(Character.id == pref.character_id))
        ).scalar_one_or_none()

    open_tasks = (
        await db.execute(
            select(Task)
            .where(Task.user_id == user.id, Task.status.in_(["todo", "in_progress"]))
            .order_by(Task.due_at.asc().nulls_last(), Task.created_at.desc())
            .limit(8)
        )
    ).scalars().all()

    active_projects = (
        await db.execute(
            select(Project)
            .where(Project.user_id == user.id, Project.status == "active")
            .order_by(Project.updated_at.desc())
            .limit(5)
        )
    ).scalars().all()

    memories = (
        await retrieve_relevant_memories(
            db, user_id=user.id, query=query, project_id=project_id, limit=8
        )
        if include_memory
        else []
    )

    lines: list[str] = ["CURRENT PERMITTED CONTEXT:"]
    if profile and profile.occupation:
        lines.append(f"- User occupation: {profile.occupation}")
    if settings_row:
        lines.append(
            f"- Memory status: {'PAUSED (do not retain or reference personal memory)' if settings_row.memory_paused else 'Active'}"
        )

    if active_projects:
        proj_str = "; ".join(f"{p.name} (id={p.id})" for p in active_projects)
        lines.append(f"- Active projects: {proj_str}")
    if open_tasks:
        task_str = "; ".join(
            f"[{t.priority}] {t.title}" + (f" (due {t.due_at.isoformat()})" if t.due_at else "")
            for t in open_tasks
        )
        lines.append(f"- Open tasks ({len(open_tasks)}): {task_str}")
    else:
        lines.append("- Open tasks: None currently scheduled.")

    if memories:
        lines.append("- Consented Memories:")
        for m in memories:
            lines.append(f"  * [{m.category}] {m.title}: {m.content}")

    return {
        "display_name": profile.display_name if profile else user.username,
        "operation_mode": settings_row.operation_mode if settings_row else "observe",
        "preferred_model": settings_row.preferred_model if settings_row else None,
        "character_name": (pref.custom_name if pref and pref.custom_name else (char.name if char else "Echo")),
        "personality_preset": pref.personality_preset if pref else "friendly",
        "custom_personality_prompt": pref.custom_personality_prompt if pref else None,
        "interaction_style": pref.interaction_style if pref else "conversational",
        "language": pref.language if pref else "en-US",
        "voice_name": pref.voice_name if pref else "Aoede",
        "speaking_speed": pref.speaking_speed if pref else 1.0,
        "context_block": "\n".join(lines),
    }
