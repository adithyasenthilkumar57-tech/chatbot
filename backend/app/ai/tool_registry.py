"""Allowlisted Gemini FunctionDeclaration schemas mapped to ECHO backend tools."""

from google.genai import types


def get_gemini_tool_declarations() -> list[types.Tool]:
    declarations = [
        types.FunctionDeclaration(
            name="list_tasks",
            description="Retrieve the user's current tasks and priorities.",
            parameters_json_schema={
                "type": "object",
                "properties": {},
            },
        ),
        types.FunctionDeclaration(
            name="list_projects",
            description="List the user's active projects.",
            parameters_json_schema={
                "type": "object",
                "properties": {},
            },
        ),
        types.FunctionDeclaration(
            name="search_memories",
            description="Search user-consented long-term memories by keyword.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query keywords"}
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="search_workspace_files",
            description="List or search files inside the user's isolated ECHO workspace.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Filename filter query"}
                },
            },
        ),
        types.FunctionDeclaration(
            name="create_task",
            description="Propose creating a new task in the user's productivity list (requires approval).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Concise task title"},
                    "description": {"type": "string", "description": "Optional details"},
                    "priority": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "urgent"],
                    },
                    "category": {"type": "string"},
                    "due_at": {
                        "type": "string",
                        "description": "Optional ISO-8601 datetime",
                    },
                },
                "required": ["title"],
            },
        ),
        types.FunctionDeclaration(
            name="schedule_reminder",
            description=(
                "Propose scheduling a reminder. ONLY call this once the exact date AND time are clear "
                "from the conversation; otherwise ask the user to clarify the time first."
            ),
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "What to remind the user about"},
                    "remind_at": {
                        "type": "string",
                        "description": "Exact ISO-8601 date-time string",
                    },
                    "message": {"type": "string"},
                },
                "required": ["title", "remind_at"],
            },
        ),
        types.FunctionDeclaration(
            name="save_memory",
            description="Propose saving a non-sensitive user preference or project fact with user consent.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": [
                            "conversation",
                            "preference",
                            "profile",
                            "project",
                            "task",
                            "custom_instruction",
                        ],
                    },
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["category", "title", "content"],
            },
        ),
        types.FunctionDeclaration(
            name="create_workspace_file",
            description="Propose creating a document inside the sandboxed ECHO workspace (requires Execute mode + approval).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["filename", "content"],
            },
        ),
        types.FunctionDeclaration(
            name="open_approved_url",
            description="Propose opening an HTTPS URL in the user's browser (requires approval).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Valid https:// URL"},
                },
                "required": ["url"],
            },
        ),
        types.FunctionDeclaration(
            name="launch_approved_app",
            description="Launch an allowlisted desktop application (notepad, calculator, browser, explorer, vscode, antigravity, terminal).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "enum": [
                            "notepad",
                            "calculator",
                            "browser",
                            "explorer",
                            "vscode",
                            "antigravity",
                            "terminal",
                        ],
                    },
                    "target_path": {
                        "type": "string",
                        "description": "Optional workspace folder or file path to open in the app",
                    },
                },
                "required": ["app_id"],
            },
        ),
        types.FunctionDeclaration(
            name="get_system_telemetry",
            description="Inspect live Windows/OS CPU, RAM, storage, battery, network status, and display brightness.",
            parameters_json_schema={"type": "object", "properties": {}},
        ),
        types.FunctionDeclaration(
            name="list_open_windows",
            description="List currently visible top-level desktop application windows.",
            parameters_json_schema={"type": "object", "properties": {}},
        ),
        types.FunctionDeclaration(
            name="control_window",
            description="Focus, minimize, maximize, or close an open desktop window by title.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "title_query": {"type": "string", "description": "Substring of the window title"},
                    "action": {
                        "type": "string",
                        "enum": ["focus", "minimize", "maximize", "close"],
                    },
                },
                "required": ["title_query", "action"],
            },
        ),
        types.FunctionDeclaration(
            name="read_workspace_file",
            description="Read text from an approved project document or summarize a PDF.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative or approved absolute file path"}
                },
                "required": ["filename"],
            },
        ),
        types.FunctionDeclaration(
            name="create_approved_directory",
            description="Create a folder inside ECHO's isolated user workspace.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "dir_path": {"type": "string", "description": "Directory path inside user workspace"}
                },
                "required": ["dir_path"],
            },
        ),
        types.FunctionDeclaration(
            name="move_or_copy_sandbox_file",
            description="Move or copy a file inside ECHO's isolated user workspace (requires approval).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "src_path": {"type": "string"},
                    "dest_path": {"type": "string"},
                    "copy_only": {"type": "boolean"},
                },
                "required": ["src_path", "dest_path"],
            },
        ),
        types.FunctionDeclaration(
            name="fetch_webpage_text",
            description="Read extracted clean text from an HTTPS webpage URL.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Valid https:// webpage URL"}
                },
                "required": ["url"],
            },
        ),
        types.FunctionDeclaration(
            name="web_search",
            description="Search the live web for recent news, documentation, current prices, or facts with cited URLs.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Concise web search query"}
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="set_system_volume",
            description="Adjust Windows master speaker volume up, down, or mute (requires approval).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["up", "down", "mute"]}
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="set_display_brightness",
            description="Set Windows display brightness between 10 and 100 percent (requires approval).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "percent": {"type": "integer", "minimum": 10, "maximum": 100}
                },
                "required": ["percent"],
            },
        ),
        types.FunctionDeclaration(
            name="search_file_contents",
            description="Search for text or symbol matches inside approved workspace/project files.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "directory": {"type": "string"},
                    "extension_filter": {"type": "string"},
                },
                "required": ["pattern"],
            },
        ),
        types.FunctionDeclaration(
            name="inspect_project_directory",
            description="Inspect a project directory layout, manifests (package.json, pyproject.toml), and git status.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path on approved workspace/desktop"}
                },
            },
        ),
        types.FunctionDeclaration(
            name="list_running_processes",
            description="List top running desktop processes with CPU and RAM utilization.",
            parameters_json_schema={"type": "object", "properties": {"limit": {"type": "integer"}}},
        ),
        types.FunctionDeclaration(
            name="search_google",
            description="Open a Google search in the desktop browser and return cited results.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "open_in_browser": {"type": "boolean"},
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="capture_desktop_screenshot",
            description="Capture a permissioned screenshot of the Windows desktop via the local Desktop Agent.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "monitor_index": {"type": "integer"},
                    "save_copy": {"type": "boolean"},
                },
            },
        ),
        types.FunctionDeclaration(
            name="run_approved_terminal",
            description="Propose running an allowlisted single developer/system command (git, python, pytest, npm, pnpm, ruff) via the Desktop Agent.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "cwd": {"type": "string"},
                    "shell": {"type": "string", "enum": ["powershell", "cmd"]},
                },
                "required": ["command"],
            },
        ),
        types.FunctionDeclaration(
            name="start_dev_server",
            description="Propose starting a supervised development server (requires confirmation).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "command": {"type": "string"},
                    "cwd": {"type": "string"},
                },
                "required": ["command"],
            },
        ),
        types.FunctionDeclaration(
            name="check_dev_logs",
            description="Read recent stdout/stderr logs from a running supervised dev server.",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "server_id": {"type": "string"},
                    "tail": {"type": "integer"},
                },
                "required": ["server_id"],
            },
        ),
        types.FunctionDeclaration(
            name="mouse_keyboard_action",
            description="Propose a controlled mouse click or keyboard input on Windows desktop (requires confirmation).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "action_type": {"type": "string", "enum": ["move", "click", "type_text", "press_key", "hotkey"]},
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "text": {"type": "string"},
                    "keys": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["action_type"],
            },
        ),
        types.FunctionDeclaration(
            name="organize_directory",
            description="Propose organizing an approved folder by file type category (requires confirmation).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                },
                "required": ["path"],
            },
        ),
    ]
    return [types.Tool(function_declarations=declarations)]
