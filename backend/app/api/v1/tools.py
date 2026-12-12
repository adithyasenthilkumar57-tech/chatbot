"""Permissions Center, Allowlisted Tools, Action Approvals, and Audit Logs endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_owned_record, get_current_user
from app.database.session import get_db
from app.models.conversation import Conversation
from app.models.governance import ActionApproval, AuditLog, Permission, ToolExecution
from app.models.user import User, UserSettings
from app.permissions.engine import ALLOWLISTED_TOOLS
from app.schemas.all import (
    ActionApprovalOut,
    ActionDecisionRequest,
    AuditLogOut,
    PermissionOut,
    PermissionUpdate,
    ToolExecutionOut,
    ToolProposeRequest,
)
from app.services.audit import record_audit
from app.tools.executor import decide_action_approval, propose_or_execute_tool


router = APIRouter(tags=["governance"])


@router.get("/permissions", response_model=list[PermissionOut])
async def list_permissions(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(select(Permission).where(Permission.user_id == user.id).order_by(Permission.scope))
    ).scalars().all()
    return [PermissionOut.model_validate(p) for p in rows]


@router.patch("/permissions", response_model=PermissionOut)
async def update_permission(
    payload: PermissionUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    perm = (
        await db.execute(
            select(Permission).where(
                Permission.user_id == user.id,
                Permission.scope == payload.scope,
            )
        )
    ).scalar_one_or_none()
    if perm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown permission scope.")
    perm.granted = payload.granted

    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    ).scalar_one_or_none()
    if settings_row:
        if payload.scope == "mic":
            settings_row.mic_permission_granted = payload.granted
        elif payload.scope == "screen":
            settings_row.screen_permission_granted = payload.granted

    await record_audit(
        db,
        user_id=user.id,
        event_type="permission_changed",
        resource_type="permission",
        resource_id=perm.id,
        details={"scope": payload.scope, "granted": payload.granted},
    )
    await db.commit()
    await db.refresh(perm)
    return PermissionOut.model_validate(perm)


@router.get("/tools")
async def list_allowlisted_tools():
    return {
        "tools": [
            {
                "name": p.name,
                "description": p.description,
                "required_mode": p.required_mode,
                "required_scope": p.required_scope,
                "risk_level": p.risk_level,
                "always_requires_confirmation": p.always_requires_confirmation,
            }
            for p in ALLOWLISTED_TOOLS.values()
        ]
    }


@router.post("/tools/propose")
async def propose_tool(
    payload: ToolProposeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Conversation, payload.conversation_id, user.id, "Conversation")
    return await propose_or_execute_tool(
        db,
        user_id=user.id,
        tool_name=payload.tool_name,
        arguments=payload.arguments,
        conversation_id=payload.conversation_id,
    )


@router.get("/approvals", response_model=list[ActionApprovalOut])
async def list_approvals(
    decision: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ActionApproval).where(ActionApproval.user_id == user.id)
    if decision:
        stmt = stmt.where(ActionApproval.decision == decision)
    rows = (await db.execute(stmt.order_by(ActionApproval.created_at.desc()).limit(100))).scalars().all()
    return [ActionApprovalOut.model_validate(a) for a in rows]


@router.post("/approvals/{approval_id}/decision")
async def decide_approval(
    approval_id: str,
    payload: ActionDecisionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await decide_action_approval(
            db, user_id=user.id, approval_id=approval_id, decision=payload.decision
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/executions", response_model=list[ToolExecutionOut])
async def list_tool_executions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(ToolExecution)
            .where(ToolExecution.user_id == user.id)
            .order_by(ToolExecution.created_at.desc())
            .limit(100)
        )
    ).scalars().all()
    return [ToolExecutionOut.model_validate(e) for e in rows]


@router.get("/audit-logs", response_model=list[AuditLogOut])
async def list_audit_logs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.user_id == user.id)
            .order_by(AuditLog.created_at.desc())
            .limit(150)
        )
    ).scalars().all()
    return [AuditLogOut.model_validate(a) for a in rows]
