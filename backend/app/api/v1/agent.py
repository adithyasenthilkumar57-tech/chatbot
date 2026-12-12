"""Autonomous task planner, execution queue, step approval, and Emergency Stop routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.planner import (
    approve_and_resume_step,
    create_agent_plan,
    emergency_stop_all,
    execute_agent_run,
)
from app.api.deps import ensure_owned_record, get_current_user
from app.database.session import get_db
from app.models.conversation import Conversation
from app.models.knowledge import AgentRun, AgentStep
from app.models.user import User, UserSettings
from app.schemas.all import AgentRunCreateRequest, AgentStepDecisionRequest


router = APIRouter(prefix="/agent", tags=["agent"])


def _serialize_step(step: AgentStep) -> dict:
    return {
        "id": step.id,
        "run_id": step.run_id,
        "step_number": step.step_number,
        "tool_name": step.tool_name,
        "rationale": step.rationale,
        "arguments": step.arguments_json,
        "risk_level": step.risk_level,
        "status": step.status,
        "approval_id": step.approval_id,
        "result": step.result_json,
        "verification_note": step.verification_note,
        "created_at": step.created_at.isoformat() if step.created_at else None,
    }


def _serialize_run(run: AgentRun, steps: list[AgentStep]) -> dict:
    return {
        "id": run.id,
        "goal": run.goal,
        "mode": run.mode,
        "status": run.status,
        "summary": run.summary,
        "created_at": run.created_at.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "steps": [_serialize_step(s) for s in steps],
    }


@router.get("/runs")
async def list_agent_runs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    runs = (
        await db.execute(
            select(AgentRun)
            .where(AgentRun.user_id == user.id)
            .order_by(AgentRun.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    if not runs:
        return {"runs": []}

    run_ids = [r.id for r in runs]
    all_steps = (
        await db.execute(
            select(AgentStep)
            .where(AgentStep.user_id == user.id, AgentStep.run_id.in_(run_ids))
            .order_by(AgentStep.step_number.asc())
        )
    ).scalars().all()
    grouped: dict[str, list[AgentStep]] = {r.id: [] for r in runs}
    for st in all_steps:
        grouped.setdefault(st.run_id, []).append(st)
    return {"runs": [_serialize_run(r, grouped.get(r.id, [])) for r in runs]}


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def create_and_run_agent_plan(
    payload: AgentRunCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_owned_record(db, Conversation, payload.conversation_id, user.id, "Conversation")
    run = await create_agent_plan(
        db,
        user=user,
        goal=payload.goal,
        mode=payload.mode,
        conversation_id=payload.conversation_id,
    )
    if payload.auto_execute:
        outcome = await execute_agent_run(db, user_id=user.id, run_id=run.id)
        return {"run": _serialize_run(outcome["run"], outcome["steps"])}

    steps = (
        await db.execute(
            select(AgentStep)
            .where(AgentStep.run_id == run.id)
            .order_by(AgentStep.step_number.asc())
        )
    ).scalars().all()
    return {"run": _serialize_run(run, steps)}


@router.post("/runs/{run_id}/steps/{step_id}/decision")
async def decide_agent_step(
    run_id: str,
    step_id: str,
    payload: AgentStepDecisionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        outcome = await approve_and_resume_step(
            db,
            user_id=user.id,
            run_id=run_id,
            step_id=step_id,
            decision=payload.decision,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"run": _serialize_run(outcome["run"], outcome["steps"])}


@router.post("/emergency-stop")
async def trigger_emergency_stop(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    summary = await emergency_stop_all(db, user_id=user.id)
    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    ).scalar_one_or_none()
    if settings_row and settings_row.operation_mode != "observe":
        settings_row.operation_mode = "observe"
        await db.commit()
    return {
        "stopped": True,
        **summary,
        "operation_mode_reset_to": "observe",
    }
