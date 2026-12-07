"""Audit logging helper ensuring all security and assistant actions are recorded cleanly."""

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance import AuditLog


async def record_audit(
    db: AsyncSession,
    *,
    user_id: str | None,
    event_type: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_type: str = "user",
    status: str = "success",
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        actor_type=actor_type,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        details_json=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    await db.flush()
    return entry
