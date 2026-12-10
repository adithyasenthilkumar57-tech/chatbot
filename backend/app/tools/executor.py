"""Safe, argument-validated allowlisted tool executor with ActionApproval gate and real Windows Hands."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.hands.system_monitor import (
    adjust_windows_volume,
    get_system_telemetry,
    set_windows_brightness,
)
from app.hands.windows_control import (
    ALLOWLISTED_APPS,
    control_window,
    create_approved_directory,
    fetch_webpage_summary_text,
    launch_application,
    list_open_windows,
    move_or_copy_sandbox_file,
    open_url_in_browser,
    read_document_or_pdf,
    search_approved_files,
)
from app.memory.service import create_memory, retrieve_relevant_memories
from app.models.governance import ActionApproval, ToolExecution
from app.models.productivity import Project, Reminder, Task
from app.permissions.engine import ALLOWLISTED_TOOLS, evaluate_tool_permission
from app.services.audit import record_audit
from app.tools.web_search import search_web_sources


def _user_sandbox_dir(user_id: str) -> Path:
    base = get_settings().storage_path / "users" / user_id / "workspace"
    base.mkdir(parents=True, exist_ok=True)
    return base.resolve()


def _safe_resolve_user_path(user_id: str, rel_path: str) -> Path:
    sandbox = _user_sandbox_dir(user_id)
    cleaned = rel_path.strip().lstrip("/\\")
    if not cleaned or ".." in Path(cleaned).parts:
        raise ValueError("Invalid workspace path: directory traversal is blocked.")
    target = (sandbox / cleaned).resolve()
    if sandbox not in target.parents and target != sandbox:
        raise ValueError("Path escapes the isolated user sandbox.")
    return target


def _summarize_action(tool_name: str, args: dict[str, Any]) -> str:
    if tool_name == "create_task":
        return f"Create task: '{args.get('title', 'Untitled')}'"
    if tool_name == "schedule_reminder":
        return f"Schedule reminder '{args.get('title', 'Reminder')}' at {args.get('remind_at', 'unspecified')}"
    if tool_name == "save_memory":
        return f"Save memory [{args.get('category', 'preference')}]: '{args.get('title', 'Note')}'"
    if tool_name == "create_workspace_file":
        return f"Write workspace file '{args.get('filename', 'note.md')}'"
    if tool_name == "create_approved_directory":
        return f"Create workspace directory '{args.get('dir_path', '')}'"
    if tool_name == "move_or_copy_sandbox_file":
        op = "Copy" if args.get("copy_only") else "Move"
        return f"{op} '{args.get('src_path', '')}' -> '{args.get('dest_path', '')}'"
    if tool_name == "delete_workspace_file":
        return f"Delete workspace file '{args.get('filename', '')}'"
    if tool_name == "open_approved_url":
        return f"Open external URL: {args.get('url', '')}"
    if tool_name == "launch_approved_app":
        return f"Launch application: {args.get('app_id', '')}"
    if tool_name == "control_window":
        return f"Window '{args.get('title_query', '')}' -> {args.get('action', 'focus')}"
    if tool_name == "set_system_volume":
        return f"Adjust system volume: {args.get('action', 'up')}"
    if tool_name == "set_display_brightness":
        return f"Set display brightness to {args.get('percent', 70)}%"
    return f"Execute {tool_name}"


async def _run_tool_logic(
    db: AsyncSession,
    *,
    user_id: str,
    tool_name: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    if tool_name == "get_system_telemetry":
        return get_system_telemetry()

    if tool_name == "list_open_windows":
        return {"windows": list_open_windows()}

    if tool_name == "list_tasks":
        tasks = (
            await db.execute(
                select(Task)
                .where(Task.user_id == user_id, Task.status != "cancelled")
                .order_by(Task.created_at.desc())
                .limit(20)
            )
        ).scalars().all()
        return {
            "tasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "status": t.status,
                    "priority": t.priority,
                    "due_at": t.due_at.isoformat() if t.due_at else None,
                }
                for t in tasks
            ]
        }

    if tool_name == "list_projects":
        projects = (
            await db.execute(
                select(Project).where(Project.user_id == user_id).order_by(Project.updated_at.desc())
            )
        ).scalars().all()
        return {
            "projects": [
                {"id": p.id, "name": p.name, "status": p.status, "description": p.description}
                for p in projects
            ]
        }

    if tool_name == "search_memories":
        query = str(args.get("query", ""))
        mems = await retrieve_relevant_memories(db, user_id=user_id, query=query, limit=6)
        return {
            "memories": [
                {"id": m.id, "category": m.category, "title": m.title, "content": m.content}
                for m in mems
            ]
        }

    if tool_name == "search_workspace_files":
        files = search_approved_files(
            user_id,
            query=str(args.get("query", "")),
            directory=args.get("directory"),
        )
        return {"files": files}

    if tool_name == "read_workspace_file":
        filename = str(args.get("filename") or args.get("file_path") or "")
        return read_document_or_pdf(user_id, filename)

    if tool_name == "fetch_webpage_text":
        return await fetch_webpage_summary_text(str(args.get("url", "")))

    if tool_name == "web_search":
        return await search_web_sources(str(args.get("query", "")))

    if tool_name == "create_task":
        title = str(args.get("title", "")).strip()
        if not title:
            raise ValueError("Task title is required.")
        due_raw = args.get("due_at")
        due_dt = datetime.fromisoformat(due_raw) if isinstance(due_raw, str) and due_raw else None
        task = Task(
            user_id=user_id,
            title=title[:240],
            description=str(args.get("description", ""))[:4000] or None,
            priority=args.get("priority", "medium")
            if args.get("priority") in {"low", "medium", "high", "urgent"}
            else "medium",
            category=str(args.get("category", "general"))[:64],
            due_at=due_dt,
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return {"task_id": task.id, "title": task.title, "status": task.status, "verified": True}

    if tool_name == "schedule_reminder":
        title = str(args.get("title", "")).strip()
        remind_raw = str(args.get("remind_at", "")).strip()
        if not title or not remind_raw:
            raise ValueError("Both 'title' and ISO-8601 'remind_at' timestamp are required.")
        remind_dt = datetime.fromisoformat(remind_raw.replace("Z", "+00:00"))
        reminder = Reminder(
            user_id=user_id,
            title=title[:240],
            message=str(args.get("message", ""))[:1000] or None,
            remind_at=remind_dt,
            status="scheduled",
            confirmed_by_user=True,
            channel="desktop",
        )
        db.add(reminder)
        await db.commit()
        await db.refresh(reminder)
        return {
            "reminder_id": reminder.id,
            "title": reminder.title,
            "remind_at": reminder.remind_at.isoformat(),
            "status": reminder.status,
            "verified": True,
        }

    if tool_name == "save_memory":
        mem = await create_memory(
            db,
            user_id=user_id,
            category=str(args.get("category", "preference")),
            title=str(args.get("title", "")),
            content=str(args.get("content", "")),
            source="assistant_approved",
            consent_granted=True,
        )
        return {"memory_id": mem.id, "title": mem.title, "category": mem.category, "verified": True}

    if tool_name == "create_approved_directory":
        return create_approved_directory(user_id, str(args.get("dir_path", "")))

    if tool_name == "create_workspace_file":
        filename = str(args.get("filename", "")).strip()
        content = str(args.get("content", ""))
        target = _safe_resolve_user_path(user_id, filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8")
        target.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        return {
            "filename": filename,
            "size_bytes": len(data),
            "sha256": digest,
            "status": "written",
            "verified": target.exists(),
        }

    if tool_name == "move_or_copy_sandbox_file":
        return move_or_copy_sandbox_file(
            user_id,
            str(args.get("src_path", "")),
            str(args.get("dest_path", "")),
            copy_only=bool(args.get("copy_only", False)),
        )

    if tool_name == "delete_workspace_file":
        filename = str(args.get("filename", "")).strip()
        target = _safe_resolve_user_path(user_id, filename)
        if not target.exists():
            raise FileNotFoundError(f"File '{filename}' does not exist.")
        target.unlink()
        return {"filename": filename, "status": "deleted", "verified": not target.exists()}

    if tool_name == "open_approved_url":
        return open_url_in_browser(str(args.get("url", "")))

    if tool_name == "launch_approved_app":
        app_id = str(args.get("app_id", "")).strip().lower()
        target_path = args.get("target_path")
        if app_id not in ALLOWLISTED_APPS:
            raise ValueError(f"App '{app_id}' is not allowlisted.")
        return launch_application(app_id, target_path=str(target_path) if target_path else None)

    if tool_name == "control_window":
        return control_window(str(args.get("title_query", "")), str(args.get("action", "focus")))

    if tool_name == "set_system_volume":
        return adjust_windows_volume(str(args.get("action", "up")))

    if tool_name == "set_display_brightness":
        return set_windows_brightness(int(args.get("percent", 70)))

    raise ValueError(f"Unsupported tool: {tool_name}")


async def propose_or_execute_tool(
    db: AsyncSession,
    *,
    user_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    conversation_id: str | None = None,
) -> dict[str, Any]:
    """Evaluate permissions, log ToolExecution, gate behind ActionApproval if needed, or execute safely."""
    decision = await evaluate_tool_permission(db, user_id=user_id, tool_name=tool_name)
    execution = ToolExecution(
        user_id=user_id,
        conversation_id=conversation_id,
        tool_name=tool_name,
        operation_mode=decision.user_mode,
        arguments_json=arguments,
        status="blocked" if not decision.allowed else ("awaiting_approval" if decision.requires_approval else "executed"),
    )
    db.add(execution)
    await db.flush()

    if not decision.allowed:
        execution.error_message = decision.reason
        await record_audit(
            db,
            user_id=user_id,
            actor_type="assistant",
            event_type="tool_blocked",
            resource_type="tool_execution",
            resource_id=execution.id,
            status="blocked",
            details={"tool": tool_name, "reason": decision.reason},
        )
        await db.commit()
        return {
            "status": "blocked",
            "tool_execution_id": execution.id,
            "reason": decision.reason,
        }

    if decision.requires_approval:
        policy = decision.policy or ALLOWLISTED_TOOLS[tool_name]
        approval = ActionApproval(
            user_id=user_id,
            tool_execution_id=execution.id,
            action_type=tool_name,
            risk_level=policy.risk_level,
            summary=_summarize_action(tool_name, arguments),
            details_json=arguments,
            decision="pending",
        )
        db.add(approval)
        await record_audit(
            db,
            user_id=user_id,
            actor_type="assistant",
            event_type="tool_approval_requested",
            resource_type="action_approval",
            resource_id=approval.id,
            details={"tool": tool_name, "risk_level": policy.risk_level},
        )
        await db.commit()
        return {
            "status": "awaiting_approval",
            "tool_execution_id": execution.id,
            "approval_id": approval.id,
            "summary": approval.summary,
            "risk_level": approval.risk_level,
        }

    # Immediate safe read-only execution
    try:
        result = await _run_tool_logic(db, user_id=user_id, tool_name=tool_name, args=arguments)
        execution.result_json = result
        execution.executed_at = datetime.now(timezone.utc)
        await record_audit(
            db,
            user_id=user_id,
            actor_type="assistant",
            event_type="tool_executed",
            resource_type="tool_execution",
            resource_id=execution.id,
            details={"tool": tool_name},
        )
        await db.commit()
        return {
            "status": "executed",
            "tool_execution_id": execution.id,
            "result": result,
        }
    except Exception as exc:
        execution.status = "failed"
        execution.error_message = str(exc)
        await db.commit()
        return {
            "status": "failed",
            "tool_execution_id": execution.id,
            "error": str(exc),
        }


async def decide_action_approval(
    db: AsyncSession,
    *,
    user_id: str,
    approval_id: str,
    decision: str,
) -> dict[str, Any]:
    approval = (
        await db.execute(
            select(ActionApproval).where(
                ActionApproval.id == approval_id,
                ActionApproval.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if approval is None:
        raise ValueError("Approval request not found.")
    if approval.decision != "pending":
        raise ValueError(f"Approval already decided: {approval.decision}")

    execution = (
        await db.execute(
            select(ToolExecution).where(
                ToolExecution.id == approval.tool_execution_id,
                ToolExecution.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if execution is None:
        raise ValueError("Associated tool execution record missing.")

    now = datetime.now(timezone.utc)
    approval.decision = decision
    approval.decided_at = now

    if decision == "rejected":
        execution.status = "rejected"
        await record_audit(
            db,
            user_id=user_id,
            event_type="tool_rejected",
            resource_type="action_approval",
            resource_id=approval.id,
            details={"tool": execution.tool_name},
        )
        await db.commit()
        return {"status": "rejected", "approval_id": approval.id, "tool_execution_id": execution.id}

    perm_check = await evaluate_tool_permission(db, user_id=user_id, tool_name=execution.tool_name)
    if not perm_check.allowed:
        execution.status = "blocked"
        execution.error_message = perm_check.reason
        await db.commit()
        return {"status": "blocked", "reason": perm_check.reason}

    try:
        result = await _run_tool_logic(
            db, user_id=user_id, tool_name=execution.tool_name, args=execution.arguments_json
        )
        execution.status = "executed"
        execution.result_json = result
        execution.executed_at = now
        await record_audit(
            db,
            user_id=user_id,
            event_type="tool_approved_and_executed",
            resource_type="action_approval",
            resource_id=approval.id,
            details={"tool": execution.tool_name},
        )
        await db.commit()
        return {
            "status": "executed",
            "approval_id": approval.id,
            "tool_execution_id": execution.id,
            "result": result,
        }
    except Exception as exc:
        execution.status = "failed"
        execution.error_message = str(exc)
        await db.commit()
        return {
            "status": "failed",
            "approval_id": approval.id,
            "error": str(exc),
        }
