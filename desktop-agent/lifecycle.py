"""Windows Desktop Agent lifecycle utilities: native toast notifications, startup registry toggle, and health metrics."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
from typing import Any

import psutil

from config import AGENT_DIR, REPO_ROOT, get_agent_settings


_START_MONOTONIC = time.monotonic()
_STARTED_AT_ISO = datetime.now(timezone.utc).isoformat()
_STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_STARTUP_VALUE_NAME = "ECHODesktopAgent"


def _build_startup_command() -> str:
    """Build the command registered under HKCU Run for background ECHO Desktop Agent supervision."""
    supervisor = AGENT_DIR / "supervisor.py"
    if platform.system() == "Windows":
        pythonw = AGENT_DIR / ".venv" / "Scripts" / "pythonw.exe"
        python_exe = AGENT_DIR / ".venv" / "Scripts" / "python.exe"
        exe = pythonw if pythonw.is_file() else (python_exe if python_exe.is_file() else Path(sys.executable))
        return f'"{exe}" "{supervisor}"'
    return f'"{sys.executable}" "{supervisor}"'


def get_startup_status() -> dict[str, Any]:
    """Read whether ECHO Desktop Agent is registered to launch on Windows user sign-in (HKCU, no admin needed)."""
    if platform.system() != "Windows":
        return {
            "ok": True,
            "supported": False,
            "enabled": False,
            "scope": "unsupported",
            "command": None,
            "message": "Automatic sign-in startup is implemented for Windows (HKCU Run).",
        }
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STARTUP_REG_PATH, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, _STARTUP_VALUE_NAME)
            return {
                "ok": True,
                "supported": True,
                "enabled": True,
                "scope": "HKCU\\Run",
                "value_name": _STARTUP_VALUE_NAME,
                "command": str(value),
            }
    except FileNotFoundError:
        return {
            "ok": True,
            "supported": True,
            "enabled": False,
            "scope": "HKCU\\Run",
            "value_name": _STARTUP_VALUE_NAME,
            "command": None,
        }
    except OSError as exc:
        return {
            "ok": False,
            "supported": True,
            "enabled": False,
            "scope": "HKCU\\Run",
            "error": f"Could not inspect startup registry entry: {exc}",
        }


def set_startup_enabled(enabled: bool) -> dict[str, Any]:
    """Enable or disable HKCU Run startup registration cleanly without requiring administrator privileges."""
    if platform.system() != "Windows":
        return {
            "ok": False,
            "verified": False,
            "supported": False,
            "enabled": False,
            "error": "Automatic sign-in startup is only supported on Windows.",
        }
    try:
        import winreg  # type: ignore

        cmd = _build_startup_command()
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE | winreg.KEY_READ
        ) as key:
            if enabled:
                winreg.SetValueEx(key, _STARTUP_VALUE_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, _STARTUP_VALUE_NAME)
                except FileNotFoundError:
                    pass
        verified_state = get_startup_status()
        ok = bool(verified_state.get("ok")) and (bool(verified_state.get("enabled")) == bool(enabled))
        return {
            "ok": ok,
            "verified": ok,
            "supported": True,
            "enabled": bool(verified_state.get("enabled")),
            "scope": "HKCU\\Run",
            "command": verified_state.get("command"),
        }
    except OSError as exc:
        return {
            "ok": False,
            "verified": False,
            "supported": True,
            "enabled": False,
            "error": f"Failed updating Windows startup entry: {exc}",
        }


def _sanitize_notification_text(value: str, max_len: int) -> str:
    cleaned = " ".join((value or "").replace("\x00", " ").split())
    return cleaned[:max_len]


def send_desktop_notification(title: str, message: str) -> dict[str, Any]:
    """Display a real native Windows toast notification (WinRT XML) without external pip packages or shell interpolation."""
    safe_title = _sanitize_notification_text(title or "ECHO", 120) or "ECHO"
    safe_message = _sanitize_notification_text(message or "", 360)
    if not safe_message:
        return {"ok": False, "verified": False, "error": "Notification message cannot be empty."}

    if platform.system() != "Windows":
        return {"ok": False, "verified": False, "error": "Native toast notifications require Windows."}

    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null; "
        "$t = [System.Security.SecurityElement]::Escape($env:ECHO_NOTIFY_TITLE); "
        "$m = [System.Security.SecurityElement]::Escape($env:ECHO_NOTIFY_BODY); "
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
        "$xml.LoadXml('<toast><visual><binding template=\"ToastText02\"><text id=\"1\">' + $t + '</text><text id=\"2\">' + $m + '</text></binding></visual></toast>'); "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
        "$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'; "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast); "
        "Write-Output 'TOAST_SENT'"
    )
    env = os.environ.copy()
    env["ECHO_NOTIFY_TITLE"] = safe_title
    env["ECHO_NOTIFY_BODY"] = safe_message

    try:
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        sent = completed.returncode == 0 and "TOAST_SENT" in (completed.stdout or "")
        if sent:
            return {
                "ok": True,
                "verified": True,
                "title": safe_title,
                "message": safe_message,
                "channel": "windows_toast",
            }
        err_out = (completed.stderr or completed.stdout or "Notification command failed.").strip()
        return {
            "ok": False,
            "verified": False,
            "channel": "windows_toast",
            "error": err_out[:400],
        }
    except Exception as exc:
        return {
            "ok": False,
            "verified": False,
            "channel": "windows_toast",
            "error": f"{type(exc).__name__}: {exc}",
        }


def read_supervisor_state() -> dict[str, Any]:
    state_file = get_agent_settings().data_path / "supervisor_state.json"
    if not state_file.is_file():
        return {"supervised": False, "restart_count": 0, "last_exit_code": None, "last_restart_at": None}
    try:
        raw = json.loads(state_file.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {
                "supervised": bool(raw.get("supervised", False)),
                "supervisor_pid": raw.get("supervisor_pid"),
                "restart_count": int(raw.get("restart_count", 0)),
                "last_exit_code": raw.get("last_exit_code"),
                "last_restart_at": raw.get("last_restart_at"),
                "updated_at": raw.get("updated_at"),
            }
    except Exception:
        pass
    return {"supervised": False, "restart_count": 0, "last_exit_code": None, "last_restart_at": None}


def get_agent_health_metrics(*, relay_connected: bool, relay_error: str | None, emergency_stop: bool) -> dict[str, Any]:
    """Return live process & host health telemetry for ECHO Desktop Agent monitoring."""
    proc = psutil.Process(os.getpid())
    mem_info = proc.memory_info()
    vm = psutil.virtual_memory()
    uptime_s = round(max(0.0, time.monotonic() - _START_MONOTONIC), 1)
    startup = get_startup_status()
    supervisor = read_supervisor_state()

    return {
        "ok": True,
        "verified": True,
        "pid": proc.pid,
        "started_at": _STARTED_AT_ISO,
        "uptime_seconds": uptime_s,
        "agent_cpu_percent": round(proc.cpu_percent(interval=0.05), 1),
        "agent_ram_mb": round(mem_info.rss / (1024**2), 1),
        "system_cpu_percent": round(psutil.cpu_percent(interval=0.05), 1),
        "system_ram_percent": round(vm.percent, 1),
        "system_ram_available_gb": round(vm.available / (1024**3), 2),
        "backend_relay_connected": relay_connected,
        "backend_relay_error": relay_error,
        "emergency_stop": emergency_stop,
        "startup": startup,
        "supervisor": supervisor,
        "repo_root": str(REPO_ROOT),
    }
