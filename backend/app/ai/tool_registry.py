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
            description="Propose launching an allowlisted desktop app (notepad, calculator, browser, explorer, vscode).",
            parameters_json_schema={
                "type": "object",
                "properties": {
                    "app_id": {
                        "type": "string",
                        "enum": ["notepad", "calculator", "browser", "explorer", "vscode"],
                    }
                },
                "required": ["app_id"],
            },
        ),
    ]
    return [types.Tool(function_declarations=declarations)]
