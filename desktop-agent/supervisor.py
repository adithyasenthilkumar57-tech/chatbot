"""Self-healing background supervisor & crash-recovery watchdog for ECHO Local Desktop Agent."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from typing import Any

import httpx

from config import AGENT_DIR, get_agent_settings
from lifecycle import send_desktop_notification


MAX_RESTARTS_PER_WINDOW = 10
RESTART_WINDOW_SECONDS = 300.0
BASE_BACKOFF_SECONDS = 1.5
MAX_BACKOFF_SECONDS = 30.0
HEALTH_POLL_INTERVAL_SECONDS = 5.0


def compute_backoff_seconds(attempt: int) -> float:
    """Bounded exponential backoff delay between crash restarts."""
    exp = max(0, attempt - 1)
    return min(MAX_BACKOFF_SECONDS, round(BASE_BACKOFF_SECONDS * (2**exp), 2))


def _configure_logger(log_path: Path) -> logging.Logger:
    logger = logging.getLogger("echo.desktop_agent.supervisor")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    return logger


def _write_state(state_path: Path, payload: dict[str, Any]) -> None:
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(state_path)
    except OSError:
        pass


def _is_agent_healthy(host: str, port: int, timeout: float = 2.0) -> bool:
    url = f"http://{host}:{port}/health"
    try:
        with httpx.Client(trust_env=False, timeout=timeout) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                body = resp.json()
                return body.get("status") == "ok" and body.get("service") == "echo-desktop-agent"
    except Exception:
        return False
    return False


def run_supervisor(*, max_runtime_seconds: float | None = None, notify_on_recovery: bool = True) -> int:
    settings = get_agent_settings()
    host = settings.echo_agent_host
    port = settings.echo_agent_port
    data_dir = settings.data_path
    state_path = data_dir / "supervisor_state.json"
    logger = _configure_logger(data_dir / "supervisor.log")

    python_exe = AGENT_DIR / ".venv" / "Scripts" / "python.exe"
    exe = str(python_exe if python_exe.is_file() else Path(sys.executable))

    stop_requested = False

    def _handle_stop(_signum: int, _frame: Any) -> None:
        nonlocal stop_requested
        stop_requested = True

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _handle_stop)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, _handle_stop)

    restart_timestamps: list[float] = []
    restart_count = 0
    last_exit_code: int | None = None
    last_restart_at: str | None = None
    child: subprocess.Popen[str] | None = None
    start_ts = time.monotonic()

    def _spawn_child() -> subprocess.Popen[str]:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.Popen(
            [exe, "-m", "uvicorn", "main:app", "--host", host, "--port", str(port)],
            cwd=str(AGENT_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=creationflags,
        )

    def _save() -> None:
        _write_state(
            state_path,
            {
                "supervised": not stop_requested,
                "supervisor_pid": os.getpid(),
                "child_pid": child.pid if child and child.poll() is None else None,
                "restart_count": restart_count,
                "last_exit_code": last_exit_code,
                "last_restart_at": last_restart_at,
            },
        )

    logger.info("ECHO Desktop Agent supervisor starting on %s:%s", host, port)
    try:
        if _is_agent_healthy(host, port):
            logger.info("Existing healthy ECHO Desktop Agent detected on %s:%s; monitoring.", host, port)
        else:
            child = _spawn_child()
            logger.info("Spawned ECHO Desktop Agent child PID %s", child.pid)
        _save()

        consecutive_unhealthy = 0
        while not stop_requested:
            if max_runtime_seconds is not None and (time.monotonic() - start_ts) >= max_runtime_seconds:
                break

            time.sleep(HEALTH_POLL_INTERVAL_SECONDS)
            if stop_requested:
                break

            if child is not None:
                rc = child.poll()
                if rc is not None:
                    last_exit_code = rc
                    logger.warning("Desktop Agent child PID %s exited unexpectedly with code %s", child.pid, rc)
                    child = None
                    now = time.monotonic()
                    restart_timestamps = [t for t in restart_timestamps if now - t <= RESTART_WINDOW_SECONDS]
                    if len(restart_timestamps) >= MAX_RESTARTS_PER_WINDOW:
                        logger.error("Exceeded %s restarts in %.0fs window; halting watchdog.", MAX_RESTARTS_PER_WINDOW, RESTART_WINDOW_SECONDS)
                        _save()
                        return 1
                    restart_timestamps.append(now)
                    restart_count += 1
                    last_restart_at = datetime.now(timezone.utc).isoformat()
                    delay = compute_backoff_seconds(len(restart_timestamps))
                    _save()
                    logger.info("Restarting Desktop Agent in %.1fs (attempt #%s)...", delay, restart_count)
                    time.sleep(delay)
                    if stop_requested:
                        break
                    child = _spawn_child()
                    _save()
                    if notify_on_recovery:
                        send_desktop_notification(
                            "ECHO Desktop Agent Recovered",
                            f"Background agent restarted automatically (recovery #{restart_count}).",
                        )
                    consecutive_unhealthy = 0
                    continue

            healthy = _is_agent_healthy(host, port)
            if healthy:
                consecutive_unhealthy = 0
            else:
                consecutive_unhealthy += 1
                if child is not None and consecutive_unhealthy >= 3:
                    logger.warning("Child PID %s failed 3 consecutive health checks; terminating for recovery.", child.pid)
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                    consecutive_unhealthy = 0
            _save()
    finally:
        stop_requested = True
        if child is not None and child.poll() is None:
            logger.info("Stopping managed Desktop Agent child PID %s", child.pid)
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
        _save()
        logger.info("ECHO Desktop Agent supervisor stopped cleanly.")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(run_supervisor())
