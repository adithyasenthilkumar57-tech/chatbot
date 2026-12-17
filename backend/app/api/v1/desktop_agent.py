"""Authenticated Backend <-> Local Windows Desktop Agent WebSocket Relay & Control API."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hmac
import json
import logging
import secrets
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models.user import User
from app.services.audit import record_audit


logger = logging.getLogger("echo.desktop_agent_relay")
router = APIRouter(prefix="/desktop-agent", tags=["desktop-agent"])


@dataclass
class ConnectedAgent:
    agent_id: str
    hostname: str
    os_name: str
    websocket: WebSocket
    user_id: str | None
    agent_port: int
    connected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DesktopAgentHub:
    def __init__(self) -> None:
        self._agents: dict[str, ConnectedAgent] = {}
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._pairing_codes: dict[str, tuple[str, datetime]] = {}

    def issue_pair_code(self, user_id: str, ttl_minutes: int = 10) -> str:
        code = secrets.token_hex(4).upper()
        self._pairing_codes[code] = (user_id, datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes))
        return code

    def redeem_pair_code(self, code: str) -> str | None:
        item = self._pairing_codes.pop(code.strip().upper(), None)
        if not item:
            return None
        user_id, expires = item
        if expires < datetime.now(timezone.utc):
            return None
        return user_id

    def register(self, conn: ConnectedAgent) -> None:
        self._agents[conn.agent_id] = conn

    def unregister(self, agent_id: str, expected_conn: ConnectedAgent | None = None) -> None:
        if expected_conn is None or self._agents.get(agent_id) is expected_conn:
            self._agents.pop(agent_id, None)

    def _visible_agents(self, user_id: str | None = None) -> list[ConnectedAgent]:
        from app.core.config import IS_VERCEL

        visible: list[ConnectedAgent] = []
        for agent in self._agents.values():
            if user_id and agent.user_id == user_id:
                visible.append(agent)
            elif agent.user_id is None and not IS_VERCEL:
                visible.append(agent)
        return visible

    def resolve_agent(self, user_id: str | None = None) -> ConnectedAgent | None:
        if user_id:
            for agent in self._agents.values():
                if agent.user_id == user_id:
                    return agent
        from app.core.config import IS_VERCEL

        if not IS_VERCEL:
            for agent in self._agents.values():
                if agent.user_id is None:
                    return agent
        return None

    def list_status(self, user_id: str | None = None) -> dict[str, Any]:
        agents = [
            {
                "agent_id": a.agent_id,
                "hostname": a.hostname,
                "os": a.os_name,
                "agent_port": a.agent_port,
                "connected_at": a.connected_at,
                "bound_to_user": bool(user_id and a.user_id == user_id) or a.user_id is None,
            }
            for a in self._visible_agents(user_id)
        ]
        return {
            "connected": len(agents) > 0,
            "agents": agents,
            "local_agent_url": get_settings().echo_desktop_agent_url,
        }

    async def execute(
        self,
        action: str,
        arguments: dict[str, Any],
        *,
        confirmed: bool = False,
        user_id: str | None = None,
        timeout_sec: float = 40.0,
    ) -> dict[str, Any] | None:
        agent = self.resolve_agent(user_id=user_id)
        if agent is None:
            return None

        req_id = str(uuid4())
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[req_id] = fut
        try:
            await agent.websocket.send_text(
                json.dumps(
                    {
                        "type": "execute_action",
                        "request_id": req_id,
                        "action": action,
                        "arguments": arguments,
                        "confirmed": confirmed,
                    }
                )
            )
            return await asyncio.wait_for(fut, timeout=timeout_sec)
        except asyncio.TimeoutError:
            return {
                "ok": False,
                "verified": False,
                "error": f"Desktop Agent timed out executing '{action}' after {timeout_sec:.0f}s.",
            }
        except Exception as exc:
            self.unregister(agent.agent_id)
            return {"ok": False, "verified": False, "error": f"Desktop Agent relay error: {exc}"}
        finally:
            self._pending.pop(req_id, None)

    def complete_request(self, request_id: str, result: dict[str, Any]) -> None:
        fut = self._pending.get(request_id)
        if fut and not fut.done():
            fut.set_result(result)


desktop_agent_hub = DesktopAgentHub()


async def dispatch_to_desktop_agent(
    action: str,
    arguments: dict[str, Any],
    *,
    confirmed: bool = False,
    user_id: str | None = None,
    timeout_sec: float = 40.0,
) -> dict[str, Any] | None:
    """Helper used by ToolExecutor/AgentPlanner to route computer actions to the live Desktop Agent."""
    return await desktop_agent_hub.execute(
        action,
        arguments,
        confirmed=confirmed,
        user_id=user_id,
        timeout_sec=timeout_sec,
    )


async def trigger_agents_emergency_stop(user_id: str | None = None) -> int:
    """Broadcast immediate emergency stop to connected Desktop Agent(s)."""
    stopped = 0
    for agent in list(desktop_agent_hub._agents.values()):
        if user_id and agent.user_id and agent.user_id != user_id:
            continue
        try:
            await agent.websocket.send_text(json.dumps({"type": "emergency_stop"}))
            stopped += 1
        except Exception:
            desktop_agent_hub.unregister(agent.agent_id)
    return stopped


def _is_loopback_ws(ws: WebSocket) -> bool:
    host = (ws.client.host if ws.client else "").lower()
    return host in {"127.0.0.1", "::1", "localhost", "testclient"}


@router.websocket("/ws")
async def desktop_agent_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    agent_id: str | None = None
    conn: ConnectedAgent | None = None
    settings = get_settings()

    try:
        raw_hello = await asyncio.wait_for(websocket.receive_text(), timeout=10.0)
        hello = json.loads(raw_hello)
        if hello.get("type") != "hello":
            await websocket.close(code=4001, reason="Expected hello frame.")
            return

        supplied_secret = str(hello.get("secret") or "")
        pair_code = str(hello.get("pair_code") or "")
        user_id: str | None = None

        if pair_code:
            user_id = desktop_agent_hub.redeem_pair_code(pair_code)
            if not user_id:
                await websocket.close(code=4003, reason="Invalid or expired pairing code.")
                return
        elif settings.echo_backend_agent_secret:
            if not hmac.compare_digest(supplied_secret, settings.echo_backend_agent_secret):
                await websocket.close(code=4003, reason="Invalid desktop agent secret.")
                return
        elif not _is_loopback_ws(websocket):
            await websocket.close(
                code=4003,
                reason="Remote desktop agent connections require ECHO_BACKEND_AGENT_SECRET or pairing code.",
            )
            return

        agent_id = str(hello.get("agent_id") or f"agent-{uuid4().hex[:8]}")
        conn = ConnectedAgent(
            agent_id=agent_id,
            hostname=str(hello.get("hostname") or "windows-host"),
            os_name=str(hello.get("os") or "Windows"),
            websocket=websocket,
            user_id=user_id,
            agent_port=int(hello.get("agent_port") or 8765),
        )
        desktop_agent_hub.register(conn)
        logger.info("Connected ECHO Desktop Agent %s (%s)", agent_id, conn.hostname)

        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type")
            if msg_type == "action_result":
                req_id = str(msg.get("request_id") or "")
                desktop_agent_hub.complete_request(req_id, msg.get("result") or {})
            elif msg_type == "pong":
                continue
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    except Exception as exc:
        logger.debug("Desktop Agent WebSocket ended (%s)", exc)
    finally:
        if agent_id:
            desktop_agent_hub.unregister(agent_id, expected_conn=conn)
            logger.info("Disconnected ECHO Desktop Agent %s", agent_id)


@router.get("/status")
async def get_desktop_agent_status(user: User = Depends(get_current_user)) -> dict[str, Any]:
    info = desktop_agent_hub.list_status(user_id=user.id)
    if info["connected"]:
        telemetry = await desktop_agent_hub.execute("system_telemetry", {}, confirmed=False, user_id=user.id, timeout_sec=6.0)
        if telemetry and telemetry.get("ok"):
            info["telemetry"] = telemetry
    return info


@router.post("/pair")
async def create_pairing_code(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    code = desktop_agent_hub.issue_pair_code(user.id)
    await record_audit(
        db,
        user_id=user.id,
        event_type="desktop_agent_pair_code_issued",
        resource_type="desktop_agent",
    )
    await db.commit()
    return {
        "pair_code": code,
        "expires_in_minutes": 10,
        "ws_endpoint": "/api/v1/desktop-agent/ws",
    }


class DesktopActionExecuteRequest(BaseModel):
    action: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    confirmed: bool = False


_READ_ONLY_DESKTOP_ACTIONS = {
    "system_telemetry",
    "agent_health_metrics",
    "get_startup_status",
    "list_windows",
    "list_running_processes",
    "search_files",
    "search_file_contents",
    "read_file",
    "list_files",
    "inspect_project",
    "inspect_webpage",
    "dev_server_logs",
    "dev_server_list",
}


class DesktopNotificationRequest(BaseModel):
    title: str = "ECHO"
    message: str


class DesktopStartupRequest(BaseModel):
    enabled: bool


@router.get("/health")
async def get_desktop_agent_health(user: User = Depends(get_current_user)) -> dict[str, Any]:
    info = desktop_agent_hub.list_status(user_id=user.id)
    if not info["connected"]:
        return {
            "connected": False,
            "agents": [],
            "message": "Local Desktop Agent is offline. Start it via scripts/start-agent.ps1 or npm run dev.",
        }
    metrics = await desktop_agent_hub.execute(
        "agent_health_metrics", {}, confirmed=False, user_id=user.id, timeout_sec=6.0
    )
    return {
        "connected": True,
        "agents": info["agents"],
        "metrics": metrics if (metrics and metrics.get("ok")) else None,
        "error": None if (metrics and metrics.get("ok")) else (metrics or {}).get("error"),
    }


@router.post("/notify")
async def send_desktop_agent_notification(
    payload: DesktopNotificationRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await desktop_agent_hub.execute(
        "send_notification",
        {"title": payload.title[:120], "message": payload.message[:360]},
        confirmed=True,
        user_id=user.id,
        timeout_sec=12.0,
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ECHO Local Desktop Agent is offline; cannot show native Windows notification.",
        )
    await record_audit(
        db,
        user_id=user.id,
        event_type="desktop_notification",
        resource_type="desktop_agent",
        status="success" if res.get("ok") else "failed",
        details={"title": payload.title[:80]},
    )
    await db.commit()
    return res


@router.get("/startup")
async def get_desktop_agent_startup(user: User = Depends(get_current_user)) -> dict[str, Any]:
    res = await desktop_agent_hub.execute(
        "get_startup_status", {}, confirmed=False, user_id=user.id, timeout_sec=6.0
    )
    if res is None:
        return {
            "connected": False,
            "supported": False,
            "enabled": False,
            "message": "Local Desktop Agent is offline; connect it to read or change Windows sign-in startup.",
        }
    return {"connected": True, **res}


@router.post("/startup")
async def update_desktop_agent_startup(
    payload: DesktopStartupRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await desktop_agent_hub.execute(
        "set_startup_enabled",
        {"enabled": payload.enabled},
        confirmed=True,
        user_id=user.id,
        timeout_sec=8.0,
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ECHO Local Desktop Agent is offline; cannot modify Windows startup registration.",
        )
    await record_audit(
        db,
        user_id=user.id,
        event_type="desktop_startup_updated",
        resource_type="desktop_agent",
        status="success" if res.get("ok") else "failed",
        details={"enabled": payload.enabled, "verified": bool(res.get("verified"))},
    )
    await db.commit()
    return {"connected": True, **res}


@router.post("/execute")
async def execute_desktop_action(
    payload: DesktopActionExecuteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if payload.action not in _READ_ONLY_DESKTOP_ACTIONS:
        from app.models.user import UserSettings

        settings_row = (
            await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
        ).scalar_one_or_none()
        mode = settings_row.operation_mode if settings_row else "observe"
        if mode == "observe":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Action blocked: ECHO is in Observe mode. Switch to Assist or Execute mode in Settings / Computer Control.",
            )
        if not payload.confirmed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Explicit user confirmation (confirmed=true) is required for mutating/control desktop actions.",
            )
    result = await desktop_agent_hub.execute(
        payload.action,
        payload.arguments,
        confirmed=payload.confirmed,
        user_id=user.id,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ECHO Local Desktop Agent is offline. Start desktop-agent/main.py or run 'npm run dev'.",
        )
    await record_audit(
        db,
        user_id=user.id,
        event_type="desktop_agent_action",
        resource_type=payload.action,
        status="success" if result.get("ok") else "failed",
        details={"confirmed": payload.confirmed, "verified": bool(result.get("verified"))},
    )
    await db.commit()
    return result
