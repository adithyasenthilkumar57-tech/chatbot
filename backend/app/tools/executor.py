"""Safe, argument-validated allowlisted tool executor with ActionApproval gate and real Windows Hands."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.desktop_agent import dispatch_to_desktop_agent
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
    if tool_name == "capture_desktop_screenshot":
        return "Capture current desktop screen via ECHO Desktop Agent"
    if tool_name == "search_google":
        return f"Search Google for '{args.get('query', '')}'"
    if tool_name == "run_approved_terminal":
        return f"Run terminal command: {args.get('command', '')}"
    if tool_name == "start_dev_server":
        return f"Start dev server '{args.get('name', 'dev-server')}': {args.get('command', '')}"
    if tool_name == "stop_dev_server":
        return f"Stop dev server '{args.get('server_id', '')}'"
    if tool_name == "mouse_keyboard_action":
        return f"Desktop input action: {args.get('action_type', '')}"
    if tool_name == "organize_directory":
        return f"Organize directory '{args.get('path', '')}'"
    return f"Execute {tool_name}"


def _raise_if_agent_rejected(res: dict[str, Any] | None, action: str) -> None:
    if res is not None and not res.get("ok"):
        raise RuntimeError(str(res.get("error") or f"Desktop Agent rejected '{action}'."))


def _normalize_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


async def _relay_or_raise(
    agent_action: str,
    arguments: dict[str, Any],
    *,
    user_id: str,
    confirmed: bool = False,
) -> dict[str, Any]:
    res = await dispatch_to_desktop_agent(
        agent_action,
        arguments,
        confirmed=confirmed,
        user_id=user_id,
    )
    if res is None:
        raise RuntimeError(
            "ECHO Local Desktop Agent is offline. Start desktop-agent/main.py (or run 'npm run dev') so ECHO can execute local Windows operations."
        )
    if not res.get("ok"):
        raise RuntimeError(str(res.get("error") or f"Desktop Agent failed executing '{agent_action}'."))
    return res


async def _run_tool_logic(
    db: AsyncSession,
    *,
    user_id: str,
    tool_name: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    if tool_name == "get_system_telemetry":
        relayed = await dispatch_to_desktop_agent("system_telemetry", {}, user_id=user_id)
        _raise_if_agent_rejected(relayed, "system_telemetry")
        if relayed and relayed.get("ok"):
            return relayed
        return get_system_telemetry()

    if tool_name == "list_open_windows":
        relayed = await dispatch_to_desktop_agent("list_windows", {}, user_id=user_id)
        _raise_if_agent_rejected(relayed, "list_windows")
        if relayed and relayed.get("ok"):
            return relayed
        return {"windows": list_open_windows()}

    if tool_name == "list_running_processes":
        relayed = await dispatch_to_desktop_agent(
            "list_running_processes", {"limit": int(args.get("limit", 25))}, user_id=user_id
        )
        _raise_if_agent_rejected(relayed, "list_running_processes")
        if relayed and relayed.get("ok"):
            return relayed
        import psutil

        procs = []
        for p in psutil.process_iter(["pid", "name", "memory_percent", "cpu_percent"]):
            try:
                procs.append(p.info)
            except Exception:
                continue
        procs.sort(key=lambda x: float(x.get("memory_percent") or 0.0), reverse=True)
        return {"processes": procs[: int(args.get("limit", 25))], "verified": True}

    if tool_name == "search_workspace_files":
        relayed = await dispatch_to_desktop_agent(
            "search_files",
            {"query": str(args.get("query", "")) or ".", "directory": args.get("directory")},
            user_id=user_id,
        )
        _raise_if_agent_rejected(relayed, "search_files")
        if relayed and relayed.get("ok"):
            return relayed
        files = search_approved_files(
            user_id,
            query=str(args.get("query", "")),
            directory=args.get("directory"),
        )
        return {"files": files}

    if tool_name == "search_file_contents":
        relayed = await dispatch_to_desktop_agent(
            "search_file_contents",
            {
                "pattern": str(args.get("pattern", "")),
                "directory": args.get("directory"),
                "extension_filter": args.get("extension_filter"),
            },
            user_id=user_id,
        )
        _raise_if_agent_rejected(relayed, "search_file_contents")
        if relayed and relayed.get("ok"):
            return relayed
        raise RuntimeError("Content search across local directories requires ECHO Desktop Agent to be connected.")

    if tool_name == "read_workspace_file":
        filename = str(args.get("filename") or args.get("file_path") or "")
        relayed = await dispatch_to_desktop_agent("read_file", {"path": filename}, user_id=user_id)
        _raise_if_agent_rejected(relayed, "read_file")
        if relayed and relayed.get("ok"):
            return relayed
        return read_document_or_pdf(user_id, filename)

    if tool_name == "inspect_project_directory":
        relayed = await dispatch_to_desktop_agent(
            "inspect_project", {"path": args.get("path")}, user_id=user_id
        )
        _raise_if_agent_rejected(relayed, "inspect_project")
        if relayed and relayed.get("ok"):
            return relayed
        files = search_approved_files(user_id, query="", directory=args.get("path"))
        return {"root": args.get("path") or "workspace", "files": files[:60], "verified": True}

    if tool_name == "fetch_webpage_text":
        relayed = await dispatch_to_desktop_agent(
            "inspect_webpage", {"url": str(args.get("url", ""))}, user_id=user_id
        )
        _raise_if_agent_rejected(relayed, "inspect_webpage")
        if relayed and relayed.get("ok"):
            return relayed
        return await fetch_webpage_summary_text(str(args.get("url", "")))

    if tool_name == "web_search":
        return await search_web_sources(str(args.get("query", "")))

    if tool_name == "search_google":
        relayed = await dispatch_to_desktop_agent(
            "search_google",
            {"query": str(args.get("query", "")), "open_in_browser": bool(args.get("open_in_browser", True))},
            confirmed=True,
            user_id=user_id,
        )
        try:
            web_res = await search_web_sources(str(args.get("query", "")))
        except Exception as exc:
            web_res = {"error": str(exc)}
        return {"desktop_browser": relayed, "search_results": web_res, "verified": bool(relayed and relayed.get("ok")) or ("results" in web_res)}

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

    if tool_name == "create_task":
        title = str(args.get("title", "")).strip()
        if not title:
            raise ValueError("Task title is required.")
        due_raw = args.get("due_at")
        due_dt = (
            _normalize_utc(datetime.fromisoformat(due_raw.replace("Z", "+00:00")))
            if isinstance(due_raw, str) and due_raw
            else None
        )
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
        remind_dt = _normalize_utc(datetime.fromisoformat(remind_raw.replace("Z", "+00:00")))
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
        relayed = await dispatch_to_desktop_agent("open_website", {"url": str(args.get("url", ""))}, user_id=user_id)
        _raise_if_agent_rejected(relayed, "open_website")
        if relayed and relayed.get("ok"):
            return relayed
        return open_url_in_browser(str(args.get("url", "")))

    if tool_name == "launch_approved_app":
        app_id = str(args.get("app_id", "")).strip().lower()
        target_path = args.get("target_path")
        if app_id not in ALLOWLISTED_APPS:
            raise ValueError(f"App '{app_id}' is not allowlisted.")
        relayed = await dispatch_to_desktop_agent(
            "launch_app",
            {"app_name": app_id, "args": [str(target_path)] if target_path else None},
            user_id=user_id,
        )
        _raise_if_agent_rejected(relayed, "launch_app")
        if relayed and relayed.get("ok"):
            return relayed
        return launch_application(app_id, target_path=str(target_path) if target_path else None)

    if tool_name == "control_window":
        action_val = str(args.get("action", "focus")).lower()
        title_q = str(args.get("title_query", ""))
        relayed = await dispatch_to_desktop_agent(
            "close_window" if action_val == "close" else "switch_window",
            {"title_query": title_q, "window_action": action_val},
            confirmed=True,
            user_id=user_id,
        )
        _raise_if_agent_rejected(relayed, "control_window")
        if relayed and relayed.get("ok"):
            return relayed
        return control_window(title_q, action_val)

    if tool_name == "set_system_volume":
        return adjust_windows_volume(str(args.get("action", "up")))

    if tool_name == "set_display_brightness":
        return set_windows_brightness(int(args.get("percent", 70)))

    if tool_name == "capture_desktop_screenshot":
        return await _relay_or_raise(
            "capture_screenshot",
            {"monitor_index": int(args.get("monitor_index", 1)), "save_copy": bool(args.get("save_copy", False))},
            user_id=user_id,
            confirmed=True,
        )

    if tool_name == "run_approved_terminal":
        return await _relay_or_raise(
            "run_terminal",
            {
                "command": str(args.get("command", "")),
                "cwd": args.get("cwd"),
                "shell": str(args.get("shell", "powershell")),
            },
            user_id=user_id,
            confirmed=True,
        )

    if tool_name == "start_dev_server":
        return await _relay_or_raise(
            "start_dev_server",
            {
                "name": str(args.get("name", "dev-server")),
                "command": str(args.get("command", "")),
                "cwd": args.get("cwd"),
            },
            user_id=user_id,
            confirmed=True,
        )

    if tool_name == "check_dev_logs":
        return await _relay_or_raise(
            "check_dev_logs",
            {"server_id": str(args.get("server_id", "")), "tail": int(args.get("tail", 60))},
            user_id=user_id,
            confirmed=False,
        )

    if tool_name == "stop_dev_server":
        return await _relay_or_raise(
            "stop_dev_server",
            {"server_id": str(args.get("server_id", ""))},
            user_id=user_id,
            confirmed=True,
        )

    if tool_name == "mouse_keyboard_action":
        return await _relay_or_raise(
            "mouse_keyboard_action",
            dict(args),
            user_id=user_id,
            confirmed=True,
        )

    if tool_name == "organize_directory":
        return await _relay_or_raise(
            "organize_directory",
            {"path": str(args.get("path", "")), "dry_run": bool(args.get("dry_run", False))},
            user_id=user_id,
            confirmed=True,
        )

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
