"""Real Windows/OS System Information, CPU/RAM/Disk Telemetry, Running Processes & Network Status."""

import os
import platform
import shutil
from typing import Any
import psutil


def get_system_info() -> dict[str, Any]:
    cpu_pct = psutil.cpu_percent(interval=0.15)
    vm = psutil.virtual_memory()
    root_drive = os.environ.get("SystemDrive", "C:") + "\\" if platform.system() == "Windows" else "/"
    disk = shutil.disk_usage(root_drive)

    battery_info = None
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            battery_info = {
                "percent": round(bat.percent, 1),
                "power_plugged": bool(bat.power_plugged),
                "secs_left": None if bat.secsleft < 0 else int(bat.secsleft),
            }
    except Exception:
        pass

    net = psutil.net_io_counters()
    active_ifaces = []
    try:
        active_ifaces = [name for name, st in psutil.net_if_stats().items() if st.isup]
    except Exception:
        pass

    return {
        "os": platform.platform(),
        "hostname": platform.node(),
        "python_version": platform.python_version(),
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
            "active_interfaces": active_ifaces[:8],
            "bytes_sent_mb": round(net.bytes_sent / (1024**2), 2) if net else 0.0,
            "bytes_recv_mb": round(net.bytes_recv / (1024**2), 2) if net else 0.0,
        },
    }


def list_running_processes(limit: int = 25) -> list[dict[str, Any]]:
    procs: list[dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "memory_percent", "cpu_percent", "status"]):
        try:
            info = p.info
            procs.append(
                {
                    "pid": info["pid"],
                    "name": info.get("name") or "unknown",
                    "memory_percent": round(float(info.get("memory_percent") or 0.0), 2),
                    "cpu_percent": round(float(info.get("cpu_percent") or 0.0), 1),
                    "status": info.get("status") or "",
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    procs.sort(key=lambda x: x["memory_percent"], reverse=True)
    return procs[: max(1, min(limit, 80))]
