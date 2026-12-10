"""Controlled mouse & keyboard automation using pyautogui or native Windows Win32 API."""

from __future__ import annotations

import ctypes
import platform
import time
from typing import Any


def _win32_click(x: int | None, y: int | None, button: str = "left", clicks: int = 1) -> None:
    user32 = ctypes.windll.user32
    if x is not None and y is not None:
        user32.SetCursorPos(int(x), int(y))
    down_flag, up_flag = (0x0008, 0x0010) if button == "right" else (0x0002, 0x0004)
    for _ in range(max(1, min(clicks, 3))):
        user32.mouse_event(down_flag, 0, 0, 0, 0)
        user32.mouse_event(up_flag, 0, 0, 0, 0)
        time.sleep(0.05)


def perform_mouse_keyboard(
    action_type: str,
    *,
    x: int | None = None,
    y: int | None = None,
    text: str | None = None,
    keys: list[str] | None = None,
    button: str = "left",
    clicks: int = 1,
) -> dict[str, Any]:
    if platform.system() != "Windows":
        return {"ok": False, "verified": False, "error": "Mouse/keyboard automation requires Windows desktop."}

    kind = action_type.strip().lower()
    try:
        import pyautogui  # type: ignore

        pyautogui.FAILSAFE = True
        if kind == "move" and x is not None and y is not None:
            pyautogui.moveTo(x, y, duration=0.2)
            return {"ok": True, "verified": True, "action": "move", "x": x, "y": y}
        if kind == "click":
            if x is not None and y is not None:
                pyautogui.click(x=x, y=y, clicks=max(1, min(clicks, 3)), button=button)
            else:
                pyautogui.click(clicks=max(1, min(clicks, 3)), button=button)
            return {"ok": True, "verified": True, "action": "click", "x": x, "y": y, "button": button}
        if kind == "type_text" and text:
            pyautogui.write(text, interval=0.015)
            return {"ok": True, "verified": True, "action": "type_text", "chars": len(text)}
        if kind == "hotkey" and keys:
            pyautogui.hotkey(*keys[:4])
            return {"ok": True, "verified": True, "action": "hotkey", "keys": keys[:4]}
        if kind == "press_key" and keys:
            pyautogui.press(keys[0])
            return {"ok": True, "verified": True, "action": "press_key", "key": keys[0]}
    except ImportError:
        pass

    # Clean native Win32 fallback when optional pyautogui package is not installed
    if kind == "move" and x is not None and y is not None:
        ctypes.windll.user32.SetCursorPos(int(x), int(y))
        return {"ok": True, "verified": True, "backend": "win32", "action": "move", "x": x, "y": y}
    if kind == "click":
        _win32_click(x, y, button=button, clicks=clicks)
        return {"ok": True, "verified": True, "backend": "win32", "action": "click", "x": x, "y": y}

    return {
        "ok": False,
        "verified": False,
        "error": f"Action '{kind}' requires pyautogui installed or valid coordinates/keys.",
    }
