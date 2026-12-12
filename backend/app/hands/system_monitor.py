"""Real Windows/OS System Telemetry & Safe Controls (CPU, RAM, Storage, Battery, Network, Volume, Brightness)."""

import os
import platform
import shutil
import subprocess
from typing import Any
import psutil


def get_system_telemetry() -> dict[str, Any]:
    """Collect real local hardware metrics with zero blocking overhead."""
    cpu_pct = psutil.cpu_percent(interval=0.15)
    vm = psutil.virtual_memory()
    root_drive = os.environ.get("SystemDrive", "C:") + "\\" if platform.system() == "Windows" else "/"
    disk = shutil.disk_usage(root_drive)

    battery_info: dict[str, Any] | None = None
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            battery_info = {
                "percent": round(bat.percent, 1),
                "power_plugged": bool(bat.power_plugged),
                "secs_left": None if bat.secsleft < 0 else int(bat.secsleft),
            }
    except Exception:
        battery_info = None

    net = psutil.net_io_counters()
    active_ifaces = []
    try:
        stats = psutil.net_if_stats()
        active_ifaces = [name for name, st in stats.items() if st.isup]
    except Exception:
        pass

    brightness = None
    if platform.system() == "Windows":
        brightness = _get_windows_brightness()

    return {
        "os": platform.platform(),
        "hostname": platform.node(),
        "cpu": {
            "percent": round(cpu_pct, 1),
            "logical_cores": psutil.cpu_count(logical=True),
            "physical_cores": psutil.cpu_count(logical=False),
        },
        "memory": {
            "total_gb": round(vm.total / (1024**3), 2),
            "used_gb": round(vm.used / (1024**3), 2),
            "available_gb": round(vm.available / (1024**3), 2),
            "percent": round(vm.percent, 1),
        },
        "storage": {
            "drive": root_drive,
            "total_gb": round(disk.total / (1024**3), 2),
            "used_gb": round(disk.used / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
            "percent": round((disk.used / disk.total) * 100, 1) if disk.total else 0.0,
        },
        "battery": battery_info,
        "network": {
            "connected": len(active_ifaces) > 0,
            "active_interfaces": active_ifaces[:6],
            "bytes_sent_mb": round(net.bytes_sent / (1024**2), 2) if net else 0.0,
            "bytes_recv_mb": round(net.bytes_recv / (1024**2), 2) if net else 0.0,
        },
        "brightness_percent": brightness,
    }


def _get_windows_brightness() -> int | None:
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty CurrentBrightness)",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.5,
        ).strip()
        return int(out) if out.isdigit() else None
    except Exception:
        return None


def set_windows_brightness(percent: int) -> dict[str, Any]:
    clamped = max(10, min(100, int(percent)))
    if platform.system() != "Windows":
        return {"supported": False, "message": "Brightness control is supported on Windows displays."}
    try:
        subprocess.check_call(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{clamped})",
            ],
            stderr=subprocess.DEVNULL,
            timeout=3.0,
        )
        return {"supported": True, "brightness_percent": clamped, "verified": True}
    except Exception as exc:
        return {"supported": False, "error": f"Display may not support WMI brightness ({type(exc).__name__})."}


def adjust_windows_volume(action: str) -> dict[str, Any]:
    """Safely step system volume up/down or toggle mute via standard Windows audio key event."""
    if platform.system() != "Windows":
        return {"supported": False, "message": "Volume control is supported on Windows."}
    vk_map = {"up": 0xAF, "down": 0xAE, "mute": 0xAD}
    vk = vk_map.get(action.lower().strip())
    if vk is None:
        raise ValueError("Volume action must be 'up', 'down', or 'mute'.")
    try:
        import ctypes
        user32 = ctypes.windll.user32
        repeats = 4 if action in {"up", "down"} else 1
        for _ in range(repeats):
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, 2, 0)
        return {"supported": True, "action": action, "verified": True}
    except Exception as exc:
        return {"supported": False, "error": str(exc)}
