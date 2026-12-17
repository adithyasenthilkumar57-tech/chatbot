"""Permission model, risk classification, short-lived pairing codes, and Emergency Stop state."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import secrets
from threading import Event, Lock


EMERGENCY_STOP_EVENT = Event()


@dataclass(frozen=True)
class AgentActionPolicy:
    action: str
    risk_level: str  # "read_only" | "normal" | "sensitive" | "destructive"
    description: str
    requires_confirmation: bool


AGENT_ACTIONS: dict[str, AgentActionPolicy] = {
    # Read-only / System inspection
    "system_telemetry": AgentActionPolicy("system_telemetry", "read_only", "Inspect CPU, RAM, disk, network, battery", False),
    "list_running_processes": AgentActionPolicy("list_running_processes", "read_only", "List top active processes", False),
    "capture_screenshot": AgentActionPolicy("capture_screenshot", "read_only", "Capture current screen with permission", False),
    "list_windows": AgentActionPolicy("list_windows", "read_only", "List open desktop windows", False),
    "search_files": AgentActionPolicy("search_files", "read_only", "Search files in approved user folders", False),
    "search_file_contents": AgentActionPolicy("search_file_contents", "read_only", "Search text inside files in approved folders", False),
    "read_file": AgentActionPolicy("read_file", "read_only", "Read supported file text (TXT/MD/PDF/DOCX/CSV/XLSX/code)", False),
    "inspect_project": AgentActionPolicy("inspect_project", "read_only", "Analyze project tree, manifests, and git status", False),
    "check_dev_logs": AgentActionPolicy("check_dev_logs", "read_only", "Read stdout/stderr from managed dev server", False),
    "inspect_webpage": AgentActionPolicy("inspect_webpage", "read_only", "Extract webpage title, text, links, and forms", False),
    "agent_health_metrics": AgentActionPolicy("agent_health_metrics", "read_only", "Inspect desktop agent uptime, CPU, RAM, relay and watchdog health", False),
    "get_startup_status": AgentActionPolicy("get_startup_status", "read_only", "Check whether ECHO Desktop Agent launches at Windows sign-in", False),
    # Normal actions
    "send_notification": AgentActionPolicy("send_notification", "normal", "Show a native Windows toast notification", False),
    "set_startup_enabled": AgentActionPolicy("set_startup_enabled", "sensitive", "Enable or disable automatic ECHO Desktop Agent launch on Windows sign-in", True),
    "launch_app": AgentActionPolicy("launch_app", "normal", "Launch an allowlisted Windows application", False),
    "switch_window": AgentActionPolicy("switch_window", "normal", "Focus, minimize, or maximize an open window", False),
    "open_website": AgentActionPolicy("open_website", "normal", "Open an HTTPS URL in Chrome/Edge", False),
    "search_google": AgentActionPolicy("search_google", "normal", "Open Google search query in browser & fetch summary", False),
    "create_directory": AgentActionPolicy("create_directory", "normal", "Create folder inside approved paths", False),
    "create_file": AgentActionPolicy("create_file", "normal", "Write or update file in approved workspace/project paths", False),
    "copy_file": AgentActionPolicy("copy_file", "normal", "Copy file inside approved directories", False),
    # Sensitive actions (require explicit confirmation unless confirmed=True by user approval)
    "move_or_rename": AgentActionPolicy("move_or_rename", "sensitive", "Move or rename a file/folder", True),
    "organize_directory": AgentActionPolicy("organize_directory", "sensitive", "Organize folder files by category", True),
    "close_window": AgentActionPolicy("close_window", "sensitive", "Close an open desktop application window", True),
    "mouse_keyboard_action": AgentActionPolicy("mouse_keyboard_action", "sensitive", "Perform mouse click, type text, or hotkey", True),
    "run_terminal": AgentActionPolicy("run_terminal", "sensitive", "Execute approved PowerShell/CMD/dev/git command", True),
    "start_dev_server": AgentActionPolicy("start_dev_server", "sensitive", "Start local development server", True),
    "stop_dev_server": AgentActionPolicy("stop_dev_server", "normal", "Stop managed development server", False),
    "browser_workflow": AgentActionPolicy("browser_workflow", "sensitive", "Execute Playwright browser workflow (fill/click)", True),
    # Destructive actions (always require explicit confirmation!)
    "delete_path": AgentActionPolicy("delete_path", "destructive", "Delete a file in approved directories", True),
}


class PairingManager:
    def __init__(self) -> None:
        self._lock = Lock()
        self._active_codes: dict[str, datetime] = {}

    def issue_code(self, ttl_minutes: int = 10) -> str:
        code = secrets.token_hex(3).upper()
        with self._lock:
            self._active_codes[code] = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
        return code

    def redeem_code(self, code: str) -> bool:
        now = datetime.now(timezone.utc)
        with self._lock:
            exp = self._active_codes.pop(code.strip().upper(), None)
        return exp is not None and exp >= now


pairing_manager = PairingManager()
