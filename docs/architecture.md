# ECHO System Architecture

## Overview

ECHO is engineered as a modular three-experience living AI companion platform:

1. **Floating Desktop Companion** (`apps/desktop` + `/floating`)
2. **Mini Assistant Window** (`apps/desktop` + `/mini` + web drawer)
3. **Full ECHO Workspace** (`apps/web`)

All three surfaces authenticate against and share the exact same FastAPI backend (`backend/`) and relational database (`database/`), ensuring unified account state, conversation history, memory permissions, tasks, and character settings.

## Layer Responsibilities

- **Frontend (`apps/web`)**: Next.js 16 + React 19 + TypeScript + Tailwind CSS v4 + Framer Motion + `@rive-app/react-canvas` + official circular ECHO brand identity (`EchoLogo`). Strictly stateless regarding secrets—never receives or stores `GEMINI_API_KEY` or `GROQ_API_KEY`.
- **Desktop Wrapper (`apps/desktop`)**: Tauri 2 + Rust providing transparent always-on-top floating windows, system tray controls (minimize-to-tray, always-on-top toggle, restart agent, quit), floating position persistence (`floating_state.json`), global shortcut (`Ctrl+Shift+E`), allowlisted native app/URL launching (Win32 `ShellExecuteW`), and managed Python supervisor child lifecycle. *(Rust compilation pending `rustup default stable` + MSVC Build Tools.)*
- **Local Desktop Agent (`desktop-agent/`)**: Isolated Python FastAPI daemon (`127.0.0.1:8765`, `desktop-agent\.venv`) paired via outbound WebSocket relay (`/api/v1/desktop-agent/ws`). Includes `lifecycle.py` (Windows `HKCU\Run` sign-in startup toggle, WinRT toast notifications, live CPU/RAM/uptime health metrics) and `supervisor.py` (self-healing watchdog with bounded exponential backoff, restart cap, and rotating logs).
- **Backend (`backend/`)**: FastAPI + Pydantic v2 + SQLAlchemy 2.0 Async + Alembic + official `google-genai` SDK + Groq Cloud client. Hosts REST APIs (`/api/v1/*`), SSE streaming chat, Desktop Agent relay (`/desktop-agent/*`), and WebSocket Gemini Live voice proxy.
- **Database (`database/` + `backend/app/models/`)**: Relational SQLAlchemy models with strict per-user isolation, foreign keys, indexes, and Alembic migrations (`0001`–`0005`). Supports PostgreSQL (`postgresql+asyncpg` + optional `pgvector`) in production and zero-config `sqlite+aiosqlite` locally.

See [ECHO_MASTER_ROADMAP.md](ECHO_MASTER_ROADMAP.md) for current milestone progress and remaining items.

## Key Architectural Decisions

- **API Key Isolation**: All Gemini calls execute exclusively in Python (`backend/app/ai/`). User-supplied keys are encrypted with Fernet derived from `ECHO_ENCRYPTION_KEY` before database storage.
- **Character Independence**: Character visuals (`assets/characters/manifest.json`) and animation state machine contracts (`assets/animations/state-machine.json`) are completely decoupled from Gemini prompts and tool logic.
- **Least-Privilege Computer Assistance**: Every assistant action passes through `backend/app/permissions/engine.py` (`OBSERVE`, `ASSIST`, `EXECUTE`) and creates persistent `ToolExecution` and `ActionApproval` records.
