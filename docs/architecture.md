# ECHO System Architecture

## Overview

ECHO is engineered as a modular three-experience living AI companion platform:

1. **Floating Desktop Companion** (`apps/desktop` + `/floating`)
2. **Mini Assistant Window** (`apps/desktop` + `/mini` + web drawer)
3. **Full ECHO Workspace** (`apps/web`)

All three surfaces authenticate against and share the exact same FastAPI backend (`backend/`) and relational database (`database/`), ensuring unified account state, conversation history, memory permissions, tasks, and character settings.

## Layer Responsibilities

- **Frontend (`apps/web`)**: Next.js 16 + React 19 + TypeScript + Tailwind CSS v4 + Framer Motion + `@rive-app/react-canvas`. Strictly stateless regarding secrets—never receives or stores `GEMINI_API_KEY`.
- **Desktop Wrapper (`apps/desktop`)**: Tauri 2 + Rust providing transparent always-on-top floating windows, system tray controls, global shortcuts (`Ctrl+Shift+E`), and allowlisted native desktop actions.
- **Backend (`backend/`)**: FastAPI + Pydantic v2 + SQLAlchemy 2.0 Async + Alembic + official `google-genai` SDK. Hosts REST APIs (`/api/v1/*`), SSE streaming chat, and WebSocket Gemini Live voice proxy.
- **Database (`database/` + `backend/app/models/`)**: 20 relational tables with strict user-level isolation, foreign keys, indexes, and Alembic migrations. Supports PostgreSQL (`postgresql+asyncpg` + optional `pgvector`) in production and zero-config `sqlite+aiosqlite` locally.

## Key Architectural Decisions

- **API Key Isolation**: All Gemini calls execute exclusively in Python (`backend/app/ai/`). User-supplied keys are encrypted with Fernet derived from `ECHO_ENCRYPTION_KEY` before database storage.
- **Character Independence**: Character visuals (`assets/characters/manifest.json`) and animation state machine contracts (`assets/animations/state-machine.json`) are completely decoupled from Gemini prompts and tool logic.
- **Least-Privilege Computer Assistance**: Every assistant action passes through `backend/app/permissions/engine.py` (`OBSERVE`, `ASSIST`, `EXECUTE`) and creates persistent `ToolExecution` and `ActionApproval` records.
