"""Permission-based Computer Assistance Engine (OBSERVE / ASSIST / EXECUTE) with 3-tier Risk Governance."""

from dataclasses import dataclass
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.governance import Permission
from app.models.user import UserSettings


MODE_RANK = {"observe": 0, "assist": 1, "execute": 2}


@dataclass(frozen=True)
class ToolPolicy:
    name: str
    description: str
    required_mode: str
    required_scope: str | None
    risk_level: str  # "low" | "moderate" | "high"
    always_requires_confirmation: bool


# Strict allowlisted tool registry — the AI model can NEVER add tools or escalate permissions.
ALLOWLISTED_TOOLS: dict[str, ToolPolicy] = {
    "list_tasks": ToolPolicy(
        name="list_tasks",
        description="Read the user's open tasks and today's priorities.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "search_memories": ToolPolicy(
        name="search_memories",
        description="Search user-consented long-term memories.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "list_projects": ToolPolicy(
        name="list_projects",
        description="List the user's active projects.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "get_system_telemetry": ToolPolicy(
        name="get_system_telemetry",
        description="Read live CPU, RAM, storage, battery, network, and brightness metrics.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "list_open_windows": ToolPolicy(
        name="list_open_windows",
        description="List currently visible desktop application windows.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "search_workspace_files": ToolPolicy(
        name="search_workspace_files",
        description="Search and list files inside ECHO's approved directories and sandbox.",
        required_mode="observe",
        required_scope="files_read",
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "read_workspace_file": ToolPolicy(
        name="read_workspace_file",
        description="Read text or PDF content from an approved directory or workspace file.",
        required_mode="observe",
        required_scope="files_read",
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "fetch_webpage_text": ToolPolicy(
        name="fetch_webpage_text",
        description="Fetch and extract clean text from a public HTTPS webpage for Research Mode.",
        required_mode="observe",
        required_scope="browser_assist",
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "web_search": ToolPolicy(
        name="web_search",
        description="Search live web sources and return cited URLs for current information.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "create_task": ToolPolicy(
        name="create_task",
        description="Create a productivity task in ECHO's task list.",
        required_mode="assist",
        required_scope="reminders",
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "schedule_reminder": ToolPolicy(
        name="schedule_reminder",
        description="Schedule a user reminder once exact date/time are known and confirmed.",
        required_mode="assist",
        required_scope="reminders",
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "save_memory": ToolPolicy(
        name="save_memory",
        description="Propose saving an approved memory snippet with explicit user consent.",
        required_mode="assist",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "open_approved_url": ToolPolicy(
        name="open_approved_url",
        description="Open an HTTPS URL in the user's default browser.",
        required_mode="assist",
        required_scope="browser_assist",
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "launch_approved_app": ToolPolicy(
        name="launch_approved_app",
        description="Launch an allowlisted desktop app (antigravity, vscode, notepad, calculator, explorer, terminal, browser).",
        required_mode="execute",
        required_scope="app_launch",
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "control_window": ToolPolicy(
        name="control_window",
        description="Focus, minimize, maximize, or close an open window.",
        required_mode="execute",
        required_scope="app_launch",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "set_system_volume": ToolPolicy(
        name="set_system_volume",
        description="Step system audio volume up/down or mute.",
        required_mode="execute",
        required_scope="app_launch",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "set_display_brightness": ToolPolicy(
        name="set_display_brightness",
        description="Adjust Windows display brightness (10-100%).",
        required_mode="execute",
        required_scope="app_launch",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "create_approved_directory": ToolPolicy(
        name="create_approved_directory",
        description="Create a folder inside the user's sandboxed ECHO workspace.",
        required_mode="execute",
        required_scope="files_write",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "create_workspace_file": ToolPolicy(
        name="create_workspace_file",
        description="Create or update a document inside the user's sandboxed ECHO workspace.",
        required_mode="execute",
        required_scope="files_write",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "move_or_copy_sandbox_file": ToolPolicy(
        name="move_or_copy_sandbox_file",
        description="Move or copy a file inside the user's sandboxed ECHO workspace.",
        required_mode="execute",
        required_scope="files_write",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "delete_workspace_file": ToolPolicy(
        name="delete_workspace_file",
        description="Delete a file inside the user's sandboxed ECHO workspace (high risk).",
        required_mode="execute",
        required_scope="files_write",
        risk_level="high",
        always_requires_confirmation=True,
    ),
    "search_file_contents": ToolPolicy(
        name="search_file_contents",
        description="Search for text/symbols inside approved user project and workspace files.",
        required_mode="observe",
        required_scope="files_read",
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "inspect_project_directory": ToolPolicy(
        name="inspect_project_directory",
        description="Analyze project directory layout, manifests, and git status.",
        required_mode="observe",
        required_scope="files_read",
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "list_running_processes": ToolPolicy(
        name="list_running_processes",
        description="Inspect top running desktop processes via local Desktop Agent.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "capture_desktop_screenshot": ToolPolicy(
        name="capture_desktop_screenshot",
        description="Capture a permissioned screenshot of the desktop screen via Desktop Agent.",
        required_mode="assist",
        required_scope="screen",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "search_google": ToolPolicy(
        name="search_google",
        description="Open Google search in desktop browser and retrieve live search context.",
        required_mode="assist",
        required_scope="browser_assist",
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "organize_directory": ToolPolicy(
        name="organize_directory",
        description="Categorize and organize files inside an approved folder.",
        required_mode="execute",
        required_scope="files_write",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "run_approved_terminal": ToolPolicy(
        name="run_approved_terminal",
        description="Run an allowlisted PowerShell/CMD/dev command via Desktop Agent (requires confirmation).",
        required_mode="execute",
        required_scope="terminal_commands",
        risk_level="high",
        always_requires_confirmation=True,
    ),
    "start_dev_server": ToolPolicy(
        name="start_dev_server",
        description="Start and monitor a local project development server via Desktop Agent.",
        required_mode="execute",
        required_scope="terminal_commands",
        risk_level="moderate",
        always_requires_confirmation=True,
    ),
    "check_dev_logs": ToolPolicy(
        name="check_dev_logs",
        description="Inspect stdout/stderr logs of a running managed dev server.",
        required_mode="observe",
        required_scope=None,
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "stop_dev_server": ToolPolicy(
        name="stop_dev_server",
        description="Stop a managed development server on the local Desktop Agent.",
        required_mode="execute",
        required_scope="terminal_commands",
        risk_level="low",
        always_requires_confirmation=True,
    ),
    "mouse_keyboard_action": ToolPolicy(
        name="mouse_keyboard_action",
        description="Perform controlled mouse click or keyboard input on desktop (high risk).",
        required_mode="execute",
        required_scope="app_launch",
        risk_level="high",
        always_requires_confirmation=True,
    ),
}


@dataclass
class PermissionDecision:
    allowed: bool
    requires_approval: bool
    reason: str
    policy: ToolPolicy | None
    user_mode: str


async def evaluate_tool_permission(
    db: AsyncSession,
    *,
    user_id: str,
    tool_name: str,
) -> PermissionDecision:
    policy = ALLOWLISTED_TOOLS.get(tool_name)
    if policy is None:
        return PermissionDecision(
            allowed=False,
            requires_approval=False,
            reason=f"Tool '{tool_name}' is not in the ECHO allowlist and is blocked.",
            policy=None,
            user_mode="observe",
        )

    settings_row = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    ).scalar_one_or_none()
    user_mode = settings_row.operation_mode if settings_row else "observe"

    if MODE_RANK.get(user_mode, 0) < MODE_RANK.get(policy.required_mode, 2):
        return PermissionDecision(
            allowed=False,
            requires_approval=False,
            reason=(
                f"Operation mode is '{user_mode.upper()}', but '{tool_name}' requires "
                f"'{policy.required_mode.upper()}' mode. Update your mode in Permissions."
            ),
            policy=policy,
            user_mode=user_mode,
        )

    if policy.required_scope:
        perm = (
            await db.execute(
                select(Permission).where(
                    Permission.user_id == user_id,
                    Permission.scope == policy.required_scope,
                )
            )
        ).scalar_one_or_none()
        if perm is None or not perm.granted:
            return PermissionDecision(
                allowed=False,
                requires_approval=False,
                reason=(
                    f"Permission '{policy.required_scope}' is currently disabled. "
                    "Enable it explicitly in Permissions."
                ),
                policy=policy,
                user_mode=user_mode,
            )

    # High-risk tools always require confirmation; in ASSIST mode write actions require confirmation.
    needs_confirmation = policy.always_requires_confirmation or (
        user_mode == "assist" and policy.required_mode != "observe"
    )
    return PermissionDecision(
        allowed=True,
        requires_approval=needs_confirmation,
        reason="Permitted under active mode and user scope grants.",
        policy=policy,
        user_mode=user_mode,
    )
