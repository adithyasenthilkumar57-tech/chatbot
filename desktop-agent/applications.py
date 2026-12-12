"""Allowlisted Windows application launching, window discovery, focusing, and closing."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import shutil
import subprocess
from typing import Any


_ALLOWLISTED_APPS: dict[str, dict[str, Any]] = {
    "chrome": {
        "label": "Google Chrome",
        "commands": ["chrome.exe", "chrome"],
        "paths": [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ],
    },
    "edge": {
        "label": "Microsoft Edge",
        "commands": ["msedge.exe", "msedge"],
        "paths": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
    },
    "vscode": {
        "label": "Visual Studio Code",
        "commands": ["code.cmd", "code", "Code.exe"],
        "paths": [
            str(Path.home() / r"AppData\Local\Programs\Microsoft VS Code\Code.exe"),
            r"C:\Program Files\Microsoft VS Code\Code.exe",
        ],
    },
    "antigravity": {
        "label": "Google Antigravity",
        "commands": ["antigravity.exe", "antigravity"],
        "paths": [
            str(Path.home() / r"AppData\Local\Programs\Antigravity\Antigravity.exe"),
            r"C:\Program Files\Antigravity\Antigravity.exe",
        ],
    },
    "explorer": {"label": "File Explorer", "commands": ["explorer.exe"], "paths": [r"C:\Windows\explorer.exe"]},
    "notepad": {"label": "Notepad", "commands": ["notepad.exe"], "paths": [r"C:\Windows\System32\notepad.exe"]},
    "calculator": {"label": "Calculator", "commands": ["calc.exe"], "paths": [r"C:\Windows\System32\calc.exe"]},
    "terminal": {
        "label": "Windows Terminal",
        "commands": ["wt.exe", "powershell.exe"],
        "paths": [str(Path.home() / r"AppData\Local\Microsoft\WindowsApps\wt.exe"), r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"],
    },
    "powershell": {"label": "PowerShell", "commands": ["powershell.exe", "pwsh.exe"], "paths": []},
    "cmd": {"label": "Command Prompt", "commands": ["cmd.exe"], "paths": [r"C:\Windows\System32\cmd.exe"]},
}


def _resolve_app(app_key: str) -> tuple[str, str] | None:
    norm = app_key.strip().lower().replace(" ", "_")
    alias_map = {
        "google_chrome": "chrome",
        "microsoft_edge": "edge",
        "msedge": "edge",
        "vs_code": "vscode",
        "code": "vscode",
        "file_explorer": "explorer",
        "windows_terminal": "terminal",
        "calc": "calculator",
    }
    canonical = alias_map.get(norm, norm)
    spec = _ALLOWLISTED_APPS.get(canonical)
    if not spec:
        return None
    for cmd in spec["commands"]:
        found = shutil.which(cmd)
        if found:
            return spec["label"], found
    for path_str in spec["paths"]:
        if Path(path_str).exists():
            return spec["label"], path_str
    return None


def launch_application(app_name: str, args: list[str] | None = None) -> dict[str, Any]:
    resolved = _resolve_app(app_name)
    if not resolved:
        return {
            "ok": False,
            "verified": False,
            "error": f"Application '{app_name}' is either not installed on this machine or not in ECHO's safe app allowlist ({', '.join(sorted(_ALLOWLISTED_APPS))}).",
        }
    label, executable = resolved
    exe_stem = Path(executable).stem.lower()
    if exe_stem in {"powershell", "pwsh", "cmd", "wt"}:
        # Never execute arbitrary command payloads through launch_application; interactive launch only.
        safe_args = []
    else:
        safe_args = [
            str(a)
            for a in (args or [])
            if len(str(a)) < 300 and not any(tok in str(a) for tok in ("\n", "\r", "&&", "||", ";"))
        ]
    creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if platform.system() == "Windows" else 0
    proc = subprocess.Popen(
        [executable, *safe_args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    return {
        "ok": True,
        "verified": proc.pid > 0,
        "application": label,
        "executable": executable,
        "pid": proc.pid,
    }


def list_open_windows(limit: int = 30) -> dict[str, Any]:
    if platform.system() != "Windows":
        return {"ok": True, "verified": True, "windows": []}
    import win32gui  # type: ignore
    import win32process  # type: ignore

    windows: list[dict[str, Any]] = []

    def _callback(hwnd: int, _: Any) -> None:
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        windows.append({"hwnd": hwnd, "title": title, "pid": pid})

    win32gui.EnumWindows(_callback, None)
    return {"ok": True, "verified": True, "count": len(windows[:limit]), "windows": windows[:limit]}


def _find_window_hwnd(title_query: str) -> tuple[int, str] | None:
    q = title_query.strip().lower()
    if not q:
        return None
    listing = list_open_windows(limit=100)
    for win in listing.get("windows", []):
        if q in win["title"].lower():
            return int(win["hwnd"]), win["title"]
    return None


def switch_window(title_query: str, action: str = "focus") -> dict[str, Any]:
    if platform.system() != "Windows":
        return {"ok": False, "verified": False, "error": "Window management requires Windows."}
    import win32con  # type: ignore
    import win32gui  # type: ignore

    match = _find_window_hwnd(title_query)
    if not match:
        return {"ok": False, "verified": False, "error": f"No visible window matching '{title_query}'."}
    hwnd, matched_title = match
    act = action.lower().strip()
    if act == "minimize":
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    elif act == "maximize":
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
    else:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
    return {"ok": True, "verified": True, "action": act, "window_title": matched_title, "hwnd": hwnd}


def close_window(title_query: str) -> dict[str, Any]:
    if platform.system() != "Windows":
        return {"ok": False, "verified": False, "error": "Window closing requires Windows."}
    import win32con  # type: ignore
    import win32gui  # type: ignore

    match = _find_window_hwnd(title_query)
    if not match:
        return {"ok": False, "verified": False, "error": f"No visible window matching '{title_query}'."}
    hwnd, matched_title = match
    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    return {"ok": True, "verified": True, "closed_window": matched_title, "hwnd": hwnd}
