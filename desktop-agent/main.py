"""ECHO Local Windows Desktop Agent — FastAPI server + secure action dispatcher."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from applications import close_window, launch_application, list_open_windows, switch_window
from audit import audit_store
from browser import inspect_webpage, open_website, run_browser_workflow, search_google
from computer import perform_mouse_keyboard
from config import get_agent_settings
from filesystem import (
    copy_file,
    create_directory,
    create_or_update_file,
    delete_path,
    inspect_project_directory,
    move_or_rename,
    organize_directory,
    read_file_text,
    search_file_contents,
    search_files,
)
from lifecycle import (
    get_agent_health_metrics,
    get_startup_status,
    send_desktop_notification,
    set_startup_enabled,
)
from permissions import AGENT_ACTIONS, EMERGENCY_STOP_EVENT, pairing_manager
from screen import capture_screenshot
from security import get_approved_roots, verify_agent_token, verify_origin
from system import get_system_info, list_running_processes
from terminal import dev_server_manager, run_terminal_command
from websocket_manager import BackendRelayClient


def _execute_sync(action: str, args: dict[str, Any], confirmed: bool) -> dict[str, Any]:
    if EMERGENCY_STOP_EVENT.is_set():
        return {
            "ok": False,
            "verified": False,
            "error": "Emergency Stop is active. Resume Desktop Agent controls before executing actions.",
        }

    policy = AGENT_ACTIONS.get(action)
    if not policy:
        return {"ok": False, "verified": False, "error": f"Unknown desktop action: '{action}'."}

    if policy.requires_confirmation and not confirmed:
        audit_store.record(
            action=action,
            arguments=args,
            risk_level=policy.risk_level,
            status="awaiting_confirmation",
            verified=False,
            summary=f"Confirmation required for {action}",
        )
        return {
            "ok": False,
            "verified": False,
            "requires_confirmation": True,
            "risk_level": policy.risk_level,
            "error": f"Action '{action}' ({policy.risk_level}) requires explicit user confirmation.",
        }

    try:
        if action == "system_telemetry":
            res = {"ok": True, "verified": True, **get_system_info()}
        elif action == "agent_health_metrics":
            res = get_agent_health_metrics(
                relay_connected=relay_client.connected,
                relay_error=relay_client.last_error,
                emergency_stop=EMERGENCY_STOP_EVENT.is_set(),
            )
        elif action == "get_startup_status":
            res = get_startup_status()
        elif action == "set_startup_enabled":
            res = set_startup_enabled(bool(args.get("enabled", False)))
        elif action == "send_notification":
            res = send_desktop_notification(
                title=str(args.get("title", "ECHO")),
                message=str(args.get("message", "")),
            )
        elif action == "list_running_processes":
            res = {"ok": True, "verified": True, "processes": list_running_processes(limit=int(args.get("limit", 25)))}
        elif action == "capture_screenshot":
            res = capture_screenshot(monitor_index=int(args.get("monitor_index", 1)), save_copy=bool(args.get("save_copy", False)))
        elif action == "list_windows":
            res = list_open_windows(limit=int(args.get("limit", 30)))
        elif action == "search_files":
            res = search_files(query=str(args.get("query", "")), directory=args.get("directory"), limit=int(args.get("limit", 40)))
        elif action == "search_file_contents":
            res = search_file_contents(
                pattern=str(args.get("pattern", "")),
                directory=args.get("directory"),
                extension_filter=args.get("extension_filter"),
                limit=int(args.get("limit", 30)),
            )
        elif action == "read_file":
            res = read_file_text(raw_path=str(args.get("path", "")), max_chars=int(args.get("max_chars", 24000)))
        elif action == "inspect_project":
            res = inspect_project_directory(raw_path=args.get("path"))
        elif action == "create_directory":
            res = create_directory(raw_path=str(args.get("path", "")))
        elif action == "create_file":
            res = create_or_update_file(raw_path=str(args.get("path", "")), content=str(args.get("content", "")), append=bool(args.get("append", False)))
        elif action == "copy_file":
            res = copy_file(src_path=str(args.get("source", "")), dst_path=str(args.get("destination", "")))
        elif action == "move_or_rename":
            res = move_or_rename(src_path=str(args.get("source", "")), dst_path=str(args.get("destination", "")))
        elif action == "organize_directory":
            res = organize_directory(raw_path=str(args.get("path", "")), dry_run=bool(args.get("dry_run", False)))
        elif action == "delete_path":
            res = delete_path(raw_path=str(args.get("path", "")))
        elif action == "launch_app":
            res = launch_application(app_name=str(args.get("app_name", "")), args=args.get("args"))
        elif action == "switch_window":
            res = switch_window(title_query=str(args.get("title_query", "")), action=str(args.get("window_action", "focus")))
        elif action == "close_window":
            res = close_window(title_query=str(args.get("title_query", "")))
        elif action == "open_website":
            res = open_website(url=str(args.get("url", "")))
        elif action == "search_google":
            res = search_google(query=str(args.get("query", "")), open_in_browser=bool(args.get("open_in_browser", True)))
        elif action == "inspect_webpage":
            res = inspect_webpage(url=str(args.get("url", "")), max_chars=int(args.get("max_chars", 8000)))
        elif action == "browser_workflow":
            res = run_browser_workflow(url=str(args.get("url", "")), steps=args.get("steps") or [], headless=bool(args.get("headless", False)))
        elif action == "mouse_keyboard_action":
            res = perform_mouse_keyboard(
                action_type=str(args.get("action_type", "")),
                x=args.get("x"),
                y=args.get("y"),
                text=args.get("text"),
                keys=args.get("keys"),
                button=str(args.get("button", "left")),
                clicks=int(args.get("clicks", 1)),
            )
        elif action == "run_terminal":
            res = run_terminal_command(
                command=str(args.get("command", "")),
                cwd=args.get("cwd"),
                shell=str(args.get("shell", "powershell")),
                timeout_sec=int(args.get("timeout_sec", 45)),
            )
        elif action == "start_dev_server":
            res = dev_server_manager.start(
                name=str(args.get("name", "dev-server")),
                command=str(args.get("command", "")),
                cwd=args.get("cwd"),
            )
        elif action == "check_dev_logs":
            res = dev_server_manager.check_logs(server_id=str(args.get("server_id", "")), tail=int(args.get("tail", 60)))
        elif action == "stop_dev_server":
            res = dev_server_manager.stop(server_id=str(args.get("server_id", "")))
        else:
            res = {"ok": False, "verified": False, "error": f"No handler bound for '{action}'."}

        ok = bool(res.get("ok"))
        audit_store.record(
            action=action,
            arguments=args,
            risk_level=policy.risk_level,
            status="executed" if ok else "failed",
            verified=bool(res.get("verified")),
            summary=f"{action} -> {'ok' if ok else 'failed'}",
            error=res.get("error"),
        )
        return res
    except Exception as exc:
        audit_store.record(
            action=action,
            arguments=args,
            risk_level=policy.risk_level,
            status="failed",
            verified=False,
            summary=f"{action} raised exception",
            error=str(exc),
        )
        return {"ok": False, "verified": False, "error": str(exc)}


async def dispatch_action(action: str, args: dict[str, Any], confirmed: bool = False) -> dict[str, Any]:
    return await asyncio.to_thread(_execute_sync, action, args, confirmed)


relay_client = BackendRelayClient(dispatch_action)


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_agent_settings().load_or_create_credentials()
    if os.getenv("ECHO_AGENT_DISABLE_RELAY", "").lower() != "true":
        relay_client.start()
    yield
    await relay_client.stop()
    dev_server_manager.stop_all()


app = FastAPI(title="ECHO Local Desktop Agent", version="1.0.0", lifespan=lifespan)

settings = get_agent_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ExecuteRequest(BaseModel):
    action: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    confirmed: bool = False


class PairRedeemRequest(BaseModel):
    code: str


class NotificationRequest(BaseModel):
    title: str = "ECHO"
    message: str


class StartupToggleRequest(BaseModel):
    enabled: bool


@app.get("/health")
def health() -> dict[str, Any]:
    creds = get_agent_settings().load_or_create_credentials()
    return {
        "status": "ok",
        "service": "echo-desktop-agent",
        "agent_id": creds["agent_id"],
        "emergency_stop": EMERGENCY_STOP_EVENT.is_set(),
        "backend_relay_connected": relay_client.connected,
    }


@app.get("/health/details")
def health_details(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    return get_agent_health_metrics(
        relay_connected=relay_client.connected,
        relay_error=relay_client.last_error,
        emergency_stop=EMERGENCY_STOP_EVENT.is_set(),
    )


@app.post("/notify")
def notify_user(
    payload: NotificationRequest,
    request: Request,
    _: str = Depends(verify_agent_token),
) -> dict[str, Any]:
    verify_origin(request)
    res = send_desktop_notification(payload.title, payload.message)
    audit_store.record(
        action="send_notification",
        arguments={"title": payload.title[:80]},
        risk_level="normal",
        status="executed" if res.get("ok") else "failed",
        verified=bool(res.get("verified")),
        summary=f"Desktop toast -> {'ok' if res.get('ok') else 'failed'}",
        error=res.get("error"),
    )
    return res


@app.get("/startup")
def startup_get(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    return get_startup_status()


@app.post("/startup")
def startup_set(
    payload: StartupToggleRequest,
    request: Request,
    _: str = Depends(verify_agent_token),
) -> dict[str, Any]:
    verify_origin(request)
    res = set_startup_enabled(payload.enabled)
    audit_store.record(
        action="set_startup_enabled",
        arguments={"enabled": payload.enabled},
        risk_level="sensitive",
        status="executed" if res.get("ok") else "failed",
        verified=bool(res.get("verified")),
        summary=f"Startup launch -> {'enabled' if payload.enabled else 'disabled'}",
        error=res.get("error"),
    )
    return res


@app.get("/status")
def status_info(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    creds = get_agent_settings().load_or_create_credentials()
    return {
        "agent_id": creds["agent_id"],
        "emergency_stop": EMERGENCY_STOP_EVENT.is_set(),
        "backend_relay_connected": relay_client.connected,
        "backend_relay_error": relay_client.last_error,
        "approved_roots": [str(p) for p in get_approved_roots()],
        "actions": [
            {
                "action": pol.action,
                "risk_level": pol.risk_level,
                "description": pol.description,
                "requires_confirmation": pol.requires_confirmation,
            }
            for pol in AGENT_ACTIONS.values()
        ],
        "dev_servers": dev_server_manager.list_all(),
    }


@app.get("/system")
def system_snapshot(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    return get_system_info()


@app.post("/pair/code")
def create_pair_code(request: Request) -> dict[str, Any]:
    verify_origin(request)
    return {"code": pairing_manager.issue_code(), "expires_in_minutes": 10}


@app.post("/pair/redeem")
def redeem_pair_code(payload: PairRedeemRequest, request: Request) -> dict[str, Any]:
    verify_origin(request)
    if not pairing_manager.redeem_code(payload.code):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired pairing code.")
    creds = get_agent_settings().load_or_create_credentials()
    return {"agent_id": creds["agent_id"], "agent_token": creds["agent_token"]}


@app.post("/emergency-stop")
def trigger_emergency_stop(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    EMERGENCY_STOP_EVENT.set()
    dev_server_manager.stop_all()
    audit_store.record(
        action="emergency_stop",
        arguments={},
        risk_level="destructive",
        status="executed",
        verified=True,
        summary="Emergency Stop activated",
    )
    return {"ok": True, "emergency_stop": True}


@app.post("/emergency-resume")
def clear_emergency_stop(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    EMERGENCY_STOP_EVENT.clear()
    audit_store.record(
        action="emergency_resume",
        arguments={},
        risk_level="sensitive",
        status="executed",
        verified=True,
        summary="Emergency Stop cleared",
    )
    return {"ok": True, "emergency_stop": False}


@app.post("/execute")
async def execute_action(
    payload: ExecuteRequest,
    request: Request,
    _: str = Depends(verify_agent_token),
) -> dict[str, Any]:
    verify_origin(request)
    return await dispatch_action(payload.action, payload.arguments, confirmed=payload.confirmed)


@app.get("/audit")
def get_audit_logs(limit: int = 40, _: str = Depends(verify_agent_token)) -> dict[str, Any]:
    return {"logs": audit_store.list_recent(limit=limit)}


@app.get("/dev-servers")
def list_dev_servers(_: str = Depends(verify_agent_token)) -> dict[str, Any]:
    return {"servers": dev_server_manager.list_all()}
