"""Approved terminal runner & managed development server supervision."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
from threading import Lock, Thread
import time
from typing import Any
from uuid import uuid4

from security import validate_safe_path


_ALLOWED_EXECUTABLES = {
    "git",
    "python",
    "py",
    "pytest",
    "node",
    "npm",
    "pnpm",
    "npx",
    "pip",
    "uv",
    "uvicorn",
    "next",
    "cargo",
    "rustc",
    "ruff",
    "eslint",
    "tsc",
    "dir",
    "ls",
    "echo",
    "where",
    "which",
    "get-childitem",
    "get-process",
    "get-date",
    "get-content",
}

_BLOCKED_FRAGMENTS = (
    "rm -rf",
    "del /s",
    "rmdir /s",
    "remove-item -recurse",
    "format ",
    "shutdown",
    "restart-computer",
    "reg delete",
    "invoke-expression",
    " iex ",
    "-encodedcommand",
    " -enc ",
    "set-mppreference",
    "cipher /w",
)


def _validate_command(command: str) -> str:
    cleaned = command.strip()
    if not cleaned:
        raise ValueError("Command cannot be empty.")
    lower = f" {cleaned.lower()} "
    for blocked in _BLOCKED_FRAGMENTS:
        if blocked in lower:
            raise ValueError(f"Blocked dangerous terminal pattern detected: '{blocked.strip()}'.")
    if any(ch in cleaned for ch in ("&&", "||", ";", "`", "$(", "\n", "\r", ">")):
        raise ValueError("Chained, redirection, multiline, or subshell operators are disallowed for safety. Run single explicit commands.")
    if "|" in cleaned:
        raise ValueError("Piped shell commands are restricted for safety.")

    tokens = shlex.split(cleaned, posix=(platform.system() != "Windows"))
    if not tokens:
        raise ValueError("Invalid command.")
    exe = Path(tokens[0]).stem.lower()
    if exe not in _ALLOWED_EXECUTABLES:
        raise ValueError(
            f"Executable '{tokens[0]}' is not in ECHO's allowlisted developer/system command set ({', '.join(sorted(_ALLOWED_EXECUTABLES))})."
        )
    return cleaned


def run_terminal_command(
    command: str,
    cwd: str | None = None,
    shell: str = "powershell",
    timeout_sec: int = 45,
) -> dict[str, Any]:
    validated_cmd = _validate_command(command)
    work_dir = validate_safe_path(cwd or ".")
    if not work_dir.is_dir():
        raise ValueError(f"Working directory is not a folder: {work_dir}")

    if platform.system() == "Windows":
        if shell.lower() == "cmd":
            argv = ["cmd.exe", "/c", validated_cmd]
        else:
            argv = ["powershell.exe", "-NoProfile", "-Command", validated_cmd]
    else:
        argv = shlex.split(validated_cmd)

    completed = subprocess.run(
        argv,
        cwd=work_dir,
        capture_output=True,
        text=True,
        timeout=max(5, min(timeout_sec, 180)),
        check=False,
    )
    return {
        "ok": completed.returncode == 0,
        "verified": completed.returncode == 0,
        "exit_code": completed.returncode,
        "cwd": str(work_dir),
        "command": validated_cmd,
        "stdout": completed.stdout[-12000:],
        "stderr": completed.stderr[-6000:],
    }


@dataclass
class ManagedDevServer:
    server_id: str
    name: str
    command: str
    cwd: str
    process: subprocess.Popen[str]
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=250))


class DevServerManager:
    def __init__(self) -> None:
        self._lock = Lock()
        self._servers: dict[str, ManagedDevServer] = {}

    def _pump_logs(self, entry: ManagedDevServer) -> None:
        assert entry.process.stdout is not None
        for line in entry.process.stdout:
            entry.logs.append(line.rstrip("\r\n"))

    def start(self, name: str, command: str, cwd: str | None = None) -> dict[str, Any]:
        validated_cmd = _validate_command(command)
        work_dir = validate_safe_path(cwd or ".")
        if not work_dir.is_dir():
            raise ValueError(f"Working directory not found: {work_dir}")

        argv = shlex.split(validated_cmd, posix=True)
        resolved_bin = shutil.which(argv[0]) or argv[0]
        if platform.system() == "Windows" and resolved_bin.lower().endswith((".cmd", ".bat")):
            argv = ["cmd.exe", "/d", "/s", "/c", resolved_bin, *argv[1:]]
        else:
            argv[0] = resolved_bin
        proc = subprocess.Popen(
            argv,
            cwd=work_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        server_id = f"srv-{uuid4().hex[:8]}"
        entry = ManagedDevServer(server_id=server_id, name=name or validated_cmd[:30], command=validated_cmd, cwd=str(work_dir), process=proc)
        with self._lock:
            if len(self._servers) > 25:
                stopped_ids = [sid for sid, s in self._servers.items() if s.process.poll() is not None]
                for sid in stopped_ids[:-10]:
                    del self._servers[sid]
            self._servers[server_id] = entry

        Thread(target=self._pump_logs, args=(entry,), daemon=True).start()
        time.sleep(0.8)
        alive = proc.poll() is None
        return {
            "ok": alive,
            "verified": alive,
            "server_id": server_id,
            "name": entry.name,
            "pid": proc.pid,
            "cwd": entry.cwd,
            "running": alive,
            "initial_logs": list(entry.logs)[-25:],
        }

    def check_logs(self, server_id: str, tail: int = 60) -> dict[str, Any]:
        with self._lock:
            entry = self._servers.get(server_id)
        if not entry:
            return {"ok": False, "verified": False, "error": f"Unknown dev server '{server_id}'."}
        running = entry.process.poll() is None
        return {
            "ok": True,
            "verified": True,
            "server_id": entry.server_id,
            "name": entry.name,
            "pid": entry.process.pid,
            "running": running,
            "exit_code": entry.process.returncode,
            "logs": list(entry.logs)[-max(1, min(tail, 200)) :],
        }

    def stop(self, server_id: str) -> dict[str, Any]:
        with self._lock:
            entry = self._servers.get(server_id)
        if not entry:
            return {"ok": False, "verified": False, "error": f"Unknown dev server '{server_id}'."}
        if entry.process.poll() is None:
            if platform.system() == "Windows":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(entry.process.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                entry.process.terminate()
            try:
                entry.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                entry.process.kill()
        return {"ok": True, "verified": entry.process.poll() is not None, "server_id": server_id, "stopped": True}

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._servers.values())
        return [
            {
                "server_id": s.server_id,
                "name": s.name,
                "command": s.command,
                "cwd": s.cwd,
                "pid": s.process.pid,
                "running": s.process.poll() is None,
            }
            for s in items
        ]

    def stop_all(self) -> None:
        for item in self.list_all():
            if item["running"]:
                self.stop(item["server_id"])


dev_server_manager = DevServerManager()
