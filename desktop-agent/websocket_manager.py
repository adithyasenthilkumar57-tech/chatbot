"""Authenticated outbound WebSocket relay client connecting Desktop Agent to ECHO Backend."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import json
import logging
import os
import platform
from typing import Any
from urllib.parse import urlparse

import websockets

from config import get_agent_settings


logger = logging.getLogger("echo.desktop_agent.ws")

ActionDispatcher = Callable[[str, dict[str, Any], bool], Awaitable[dict[str, Any]]]


def _derive_ws_url(backend_url: str) -> str:
    parsed = urlparse(backend_url.rstrip("/"))
    scheme = "wss" if parsed.scheme == "https" else "ws"
    return f"{scheme}://{parsed.netloc}/api/v1/desktop-agent/ws"


class BackendRelayClient:
    def __init__(self, dispatcher: ActionDispatcher) -> None:
        self._dispatcher = dispatcher
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self.connected: bool = False
        self.last_error: str | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self.connected = False

    async def _run_loop(self) -> None:
        settings = get_agent_settings()
        ws_url = _derive_ws_url(settings.echo_backend_url)
        creds = settings.load_or_create_credentials()
        backoff = 1.5

        while not self._stop_event.is_set():
            try:
                parsed_ws = urlparse(ws_url)
                is_loopback = (parsed_ws.hostname or "").lower() in {"127.0.0.1", "localhost", "::1"}
                connect_kwargs: dict[str, Any] = {
                    "ping_interval": 20,
                    "ping_timeout": 15,
                    "max_size": 12 * 1024 * 1024,
                }
                if is_loopback:
                    connect_kwargs["proxy"] = None
                async with websockets.connect(ws_url, **connect_kwargs) as ws:
                    hello = {
                        "type": "hello",
                        "agent_id": creds["agent_id"],
                        "hostname": platform.node(),
                        "os": platform.platform(),
                        "secret": settings.echo_backend_agent_secret or "",
                        "pair_code": os.getenv("ECHO_AGENT_PAIR_CODE", ""),
                        "agent_port": settings.echo_agent_port,
                        "capabilities": [
                            "system_telemetry",
                            "agent_health_metrics",
                            "send_notification",
                            "get_startup_status",
                            "set_startup_enabled",
                        ],
                    }
                    await ws.send(json.dumps(hello))
                    self.connected = True
                    self.last_error = None
                    backoff = 1.5
                    active_tasks: set[asyncio.Task[None]] = set()
                    send_lock = asyncio.Lock()

                    async def _handle_action(msg_obj: dict[str, Any]) -> None:
                        req_id = msg_obj.get("request_id")
                        action = str(msg_obj.get("action") or "")
                        args = msg_obj.get("arguments") or {}
                        confirmed = bool(msg_obj.get("confirmed", False))
                        try:
                            result = await self._dispatcher(action, args, confirmed)
                        except Exception as exc:
                            result = {"ok": False, "verified": False, "error": str(exc)}
                        async with send_lock:
                            await ws.send(
                                json.dumps(
                                    {
                                        "type": "action_result",
                                        "request_id": req_id,
                                        "result": result,
                                    }
                                )
                            )

                    try:
                        while not self._stop_event.is_set():
                            raw = await ws.recv()
                            try:
                                msg = json.loads(raw)
                            except (json.JSONDecodeError, TypeError, ValueError):
                                continue
                            msg_type = msg.get("type")

                            if msg_type == "ping":
                                async with send_lock:
                                    await ws.send(json.dumps({"type": "pong"}))
                            elif msg_type == "emergency_stop":
                                from permissions import EMERGENCY_STOP_EVENT
                                from terminal import dev_server_manager

                                EMERGENCY_STOP_EVENT.set()
                                dev_server_manager.stop_all()
                                for t in list(active_tasks):
                                    t.cancel()
                            elif msg_type == "execute_action":
                                task = asyncio.create_task(_handle_action(msg))
                                active_tasks.add(task)
                                task.add_done_callback(active_tasks.discard)
                    finally:
                        for t in list(active_tasks):
                            t.cancel()
                        if active_tasks:
                            await asyncio.gather(*active_tasks, return_exceptions=True)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected = False
                self.last_error = str(exc)
                logger.debug("Backend relay disconnected (%s); retrying in %.1fs", exc, backoff)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(backoff * 1.6, 15.0)
