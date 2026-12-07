"""Permission-based Computer Assistance Engine (OBSERVE / ASSIST / EXECUTE)."""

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
    risk_level: str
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
    "search_workspace_files": ToolPolicy(
        name="search_workspace_files",
        description="Search and list files inside the user's sandboxed ECHO workspace.",
        required_mode="observe",
        required_scope="files_read",
        risk_level="low",
        always_requires_confirmation=False,
    ),
    "read_workspace_file": ToolPolicy(
        name="read_workspace_file",
        description="Read a text excerpt from a file inside the user's sandboxed ECHO workspace.",
        required_mode="observe",
        required_scope="files_read",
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
    "create_workspace_file": ToolPolicy(
        name="create_workspace_file",
        description="Create or update a document inside the user's sandboxed ECHO workspace.",
        required_mode="execute",
        required_scope="files_write",
        risk_level="medium",
        always_requires_confirmation=True,
    ),
    "delete_workspace_file": ToolPolicy(
        name="delete_workspace_file",
        description="Delete a file inside the user's sandboxed ECHO workspace.",
        required_mode="execute",
        required_scope="files_write",
        risk_level="high",
        always_requires_confirmation=True,
    ),
    "open_approved_url": ToolPolicy(
        name="open_approved_url",
        description="Open an HTTPS URL in the user's default browser after approval.",
        required_mode="assist",
        required_scope="browser_assist",
        risk_level="medium",
        always_requires_confirmation=True,
    ),
    "launch_approved_app": ToolPolicy(
        name="launch_approved_app",
        description="Launch an allowlisted desktop application (e.g. notepad, calculator, vscode, browser).",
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
                f"'{policy.required_mode.upper()}' mode. Update your mode in Settings -> Permissions."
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
                    "Enable it explicitly in Settings -> Permissions."
                ),
                policy=policy,
                user_mode=user_mode,
            )

    # In ASSIST mode, even low-risk write actions always stay pending approval.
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
