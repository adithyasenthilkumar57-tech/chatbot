"""Autonomous Multi-Step AI Agent Planner, Execution Queue, Verification & Emergency Stop."""

from datetime import datetime, timezone
import json
from typing import Any

from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.ai.models_registry import get_fallback_models, resolve_chat_model
from app.ai.modes import detect_echo_mode
from app.api.v1.desktop_agent import trigger_agents_emergency_stop
from app.models.knowledge import AgentRun, AgentStep
from app.models.user import User
from app.permissions.engine import ALLOWLISTED_TOOLS
from app.services.audit import record_audit
from app.tools.executor import decide_action_approval, propose_or_execute_tool


class PlannedStepSchema(BaseModel):
    tool_name: str
    rationale: str
    arguments_json: str = Field(default="{}", description="JSON-encoded arguments object")


class AgentPlanSchema(BaseModel):
    mode: str
    steps: list[PlannedStepSchema]


def _heuristic_fallback_plan(goal: str) -> list[dict[str, Any]]:
    low = goal.lower()
    steps: list[dict[str, Any]] = []
    if any(w in low for w in ("cpu", "ram", "memory", "disk", "battery", "system", "health")):
        steps.append(
            {
                "tool_name": "get_system_telemetry",
                "rationale": "Inspect live CPU, memory, storage, battery, and network metrics.",
                "arguments": {},
            }
        )
    if any(w in low for w in ("process", "running task", "task manager")):
        steps.append(
            {
                "tool_name": "list_running_processes",
                "rationale": "Inspect active Windows processes and memory consumption.",
                "arguments": {"limit": 15},
            }
        )
    if any(w in low for w in ("window", "running apps", "open windows")):
        steps.append(
            {
                "tool_name": "list_open_windows",
                "rationale": "List currently visible open desktop windows.",
                "arguments": {},
            }
        )
    if any(w in low for w in ("screenshot", "screen", "what is on my screen")):
        steps.append(
            {
                "tool_name": "capture_desktop_screenshot",
                "rationale": "Capture current screen with explicit user permission.",
                "arguments": {},
            }
        )
    if any(w in low for w in ("inspect", "architecture", "project")):
        steps.append(
            {
                "tool_name": "inspect_project_directory",
                "rationale": "Inspect project layout, package manifests, and git status.",
                "arguments": {},
            }
        )
    if any(w in low for w in ("react", "find", "file", "readme", "code", "folder")):
        steps.append(
            {
                "tool_name": "search_workspace_files",
                "rationale": "Search approved project and workspace directories for relevant files.",
                "arguments": {"query": "README" if "readme" in low else ""},
            }
        )
    if "google" in low or ("search" in low and "file" not in low):
        steps.append(
            {
                "tool_name": "search_google",
                "rationale": "Search Google / web sources and gather live citations.",
                "arguments": {"query": goal[:120], "open_in_browser": True},
            }
        )
    if "antigravity" in low:
        steps.append(
            {
                "tool_name": "launch_approved_app",
                "rationale": "Launch Antigravity development environment.",
                "arguments": {"app_id": "antigravity"},
            }
        )
    elif "vscode" in low or "vs code" in low:
        steps.append(
            {
                "tool_name": "launch_approved_app",
                "rationale": "Launch VS Code editor.",
                "arguments": {"app_id": "vscode"},
            }
        )
    if "task" in low or "todo" in low:
        steps.append(
            {
                "tool_name": "list_tasks",
                "rationale": "Check existing tasks and priorities.",
                "arguments": {},
            }
        )
    if not steps:
        steps.append(
            {
                "tool_name": "list_projects",
                "rationale": "Inspect active user projects to ground the requested goal.",
                "arguments": {},
            }
        )
    return steps[:6]


async def create_agent_plan(
    db: AsyncSession,
    *,
    user: User,
    goal: str,
    mode: str = "auto",
    conversation_id: str | None = None,
) -> AgentRun:
    resolved_mode = detect_echo_mode(None if mode == "auto" else mode, goal)
    run = AgentRun(
        user_id=user.id,
        conversation_id=conversation_id,
        goal=goal.strip(),
        mode=resolved_mode,
        status="planned",
    )
    db.add(run)
    await db.flush()

    planned_steps: list[dict[str, Any]] = []
    key_info = await resolve_user_gemini_key(db, user.id)
    if key_info.api_key:
        allowed_desc = "\n".join(
            f"- {name}: {p.description} (risk={p.risk_level}, min_mode={p.required_mode})"
            for name, p in ALLOWLISTED_TOOLS.items()
        )
        prompt = (
            f"Break this user goal into 1 to 6 sequential, verifiable steps using ONLY these allowlisted tools:\n"
            f"{allowed_desc}\n\nGoal: {goal}\nMode: {resolved_mode}"
        )
        svc = GeminiClientService(key_info.api_key)
        for cand in get_fallback_models(resolve_chat_model(None, None)):
            try:
                resp = await svc.client.aio.models.generate_content(
                    model=cand,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=AgentPlanSchema,
                        temperature=0.2,
                    ),
                )
                parsed = json.loads(resp.text or "{}")
                for item in parsed.get("steps", [])[:6]:
                    tname = item.get("tool_name", "")
                    if tname in ALLOWLISTED_TOOLS:
                        raw_args = item.get("arguments_json", "{}")
                        args_obj = json.loads(raw_args) if isinstance(raw_args, str) else {}
                        planned_steps.append(
                            {
                                "tool_name": tname,
                                "rationale": str(item.get("rationale", tname))[:300],
                                "arguments": args_obj if isinstance(args_obj, dict) else {},
                            }
                        )
                break
            except APIError as err:
                if getattr(err, "code", None) in {404, 429, 500, 503}:
                    continue
                break
            except Exception:
                break

    if not planned_steps:
        planned_steps = _heuristic_fallback_plan(goal)

    for idx, st in enumerate(planned_steps, start=1):
        policy = ALLOWLISTED_TOOLS[st["tool_name"]]
        db.add(
            AgentStep(
                run_id=run.id,
                user_id=user.id,
                step_number=idx,
                tool_name=st["tool_name"],
                rationale=st["rationale"],
                arguments_json=st["arguments"],
                risk_level=policy.risk_level,
                status="pending",
            )
        )

    await record_audit(
        db,
        user_id=user.id,
        event_type="agent_plan_created",
        resource_type="agent_run",
        resource_id=run.id,
        details={"goal": goal[:120], "steps": len(planned_steps), "mode": resolved_mode},
    )
    await db.commit()
    await db.refresh(run)
    return run


async def execute_agent_run(db: AsyncSession, *, user_id: str, run_id: str) -> dict[str, Any]:
    run = (
        await db.execute(select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id))
    ).scalar_one_or_none()
    if run is None:
        raise ValueError("Agent run not found.")
    if run.status == "cancelled":
        return {"run": run, "steps": []}

    run.status = "running"
    steps = (
        await db.execute(
            select(AgentStep)
            .where(AgentStep.run_id == run_id, AgentStep.user_id == user_id)
            .order_by(AgentStep.step_number.asc())
        )
    ).scalars().all()

    for step in steps:
        if step.status in {"verified", "cancelled"}:
            continue
        if step.status == "awaiting_approval":
            run.status = "awaiting_approval"
            await db.commit()
            return {"run": run, "steps": steps}

        step.status = "running"
        await db.flush()

        outcome = await propose_or_execute_tool(
            db,
            user_id=user_id,
            tool_name=step.tool_name,
            arguments=step.arguments_json,
            conversation_id=run.conversation_id,
        )
        status_val = outcome.get("status")
        if status_val == "executed":
            step.status = "verified"
            step.result_json = outcome.get("result")
            step.verification_note = "Executed and verified through ECHO permission engine."
        elif status_val == "awaiting_approval":
            step.status = "awaiting_approval"
            step.approval_id = outcome.get("approval_id")
            step.verification_note = "Paused awaiting explicit user confirmation."
            run.status = "awaiting_approval"
            await db.commit()
            return {"run": run, "steps": steps}
        elif status_val == "blocked":
            step.status = "blocked"
            step.verification_note = outcome.get("reason")
        else:
            step.status = "failed"
            step.verification_note = outcome.get("error")

    all_done = all(s.status in {"verified", "blocked", "failed", "cancelled"} for s in steps)
    if all_done:
        verified_count = sum(1 for s in steps if s.status == "verified")
        run.status = "completed" if verified_count > 0 or not steps else "failed"
        run.completed_at = datetime.now(timezone.utc)
        run.summary = f"Completed {verified_count}/{len(steps)} planned steps with verification."
    await db.commit()
    return {"run": run, "steps": steps}


async def approve_and_resume_step(
    db: AsyncSession,
    *,
    user_id: str,
    run_id: str,
    step_id: str,
    decision: str,
) -> dict[str, Any]:
    run = (
        await db.execute(
            select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id)
        )
    ).scalar_one_or_none()
    if run is None:
        raise ValueError("Agent run not found.")
    if run.status == "cancelled":
        raise ValueError("Agent run was cancelled via Emergency Stop.")

    step = (
        await db.execute(
            select(AgentStep).where(
                AgentStep.id == step_id,
                AgentStep.run_id == run_id,
                AgentStep.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if step is None or not step.approval_id:
        raise ValueError("Pending step approval not found.")
    if step.status != "awaiting_approval":
        raise ValueError(f"Step is not awaiting approval (status: {step.status}).")

    res = await decide_action_approval(
        db, user_id=user_id, approval_id=step.approval_id, decision=decision
    )
    if res.get("status") == "executed":
        step.status = "verified"
        step.result_json = res.get("result")
        step.verification_note = "User approved and verified."
    elif res.get("status") == "rejected":
        step.status = "cancelled"
        step.verification_note = "Rejected by user."
    else:
        step.status = "failed"
        step.verification_note = res.get("reason") or res.get("error")
    await db.commit()
    return await execute_agent_run(db, user_id=user_id, run_id=run_id)


async def emergency_stop_all(db: AsyncSession, *, user_id: str) -> dict[str, int]:
    """Immediately cancel all active/pending autonomous runs and pause Execute mode back to Observe."""
    runs = (
        await db.execute(
            select(AgentRun).where(
                AgentRun.user_id == user_id,
                AgentRun.status.in_(["planned", "running", "awaiting_approval"]),
            )
        )
    ).scalars().all()
    steps = (
        await db.execute(
            select(AgentStep).where(
                AgentStep.user_id == user_id,
                AgentStep.status.in_(["pending", "running", "awaiting_approval"]),
            )
        )
    ).scalars().all()

    now = datetime.now(timezone.utc)
    for r in runs:
        r.status = "cancelled"
        r.completed_at = now
        r.summary = "Stopped via Emergency Stop."
    for s in steps:
        s.status = "cancelled"
        s.verification_note = "Stopped via Emergency Stop."

    stopped_agents = await trigger_agents_emergency_stop(user_id=user_id)
    await record_audit(
        db,
        user_id=user_id,
        event_type="emergency_stop_triggered",
        resource_type="agent_run",
        status="success",
        details={"cancelled_runs": len(runs), "cancelled_steps": len(steps), "stopped_desktop_agents": stopped_agents},
    )
    await db.commit()
    return {"cancelled_runs": len(runs), "cancelled_steps": len(steps), "stopped_desktop_agents": stopped_agents}
