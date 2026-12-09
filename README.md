# ECHO — Living AI Companion

**Tagline:** *Your AI. Always Around.*

ECHO is a full-stack personal AI companion built with **Google Gemini**, **FastAPI**, **Next.js (React 19 + TypeScript + Tailwind v4)**, **Rive / Modular Vector Character Animation**, and **Tauri 2 (Rust)** for an always-on-top desktop companion.

---

## Core Capabilities

1. **Three Connected Experiences**:
   - **Floating Desktop Companion** (`/floating` & Tauri transparent always-on-top window)
   - **Mini Assistant Window** (`/mini` & interactive companion drawer)
   - **Full ECHO Workspace** (Home, Companion, Chat, Voice, Tasks, Projects, Files, Memory, Character Studio, Integrations & Permissions, Settings)
2. **Modular Character Engine & Studio**:
   - **11 Smooth Animation States**: `IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `HAPPY`, `CONFUSED`, `SURPRISED`, `WORKING`, `NOTIFICATION`, `SLEEPING`, `ERROR`
   - **Interchangeable Characters** (`assets/characters/manifest.json`):
     - `anya-forger` *(Private Prototype Only — requires Spy x Family rights clearance before commercial/public distribution)*
     - `echo-lumina` *(Original IP-clear ECHO character)*
     - `atlas-pulse` *(Minimalist engineering guardian)*
   - Supports **Rive (`.riv`)** state machines via `@rive-app/react-canvas` with automatic fallback to the interactive SVG/Framer Motion rig and reserved Three.js 3D adapter slot.
3. **Google Gemini Intelligence (`google-genai` SDK)**:
   - Streaming responses (`gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-4-carbon`, `gemini-4-neon`)
   - Function calling, multimodal screen vision, Gemini Live bidirectional voice WebSockets (`gemini-4-live`), TTS (`gemini-3.8-flash-tts`), and STT (`gemini-3.5-transcribe`)
   - API keys are **strictly backend-only** (`GEMINI_API_KEY` in `.env` or Fernet-encrypted per-user vault)
4. **Voice-First Interaction**:
   - Explicit microphone permission guard, voice activity / Web Speech + Gemini TTS/STT pipeline, audio-amplitude lip-sync, and barge-in interruption
5. **Permission-Gated Screen Understanding & Computer Assistance**:
   - `OBSERVE`, `ASSIST`, and `EXECUTE` operation modes
   - Allowlisted tools, confirmation approval queue (`action_approvals`), sandboxed file operations, prompt-injection isolation (`<untrusted_data>`), and full `audit_logs`
6. **20-Table Relational Database & Migrations**:
   - SQLAlchemy 2.0 Async + Alembic (`database/migrations/`), supporting **PostgreSQL + pgvector** (`docker-compose.yml`) and zero-config local **SQLite (`aiosqlite`)**

---

## Quick Start

### 1. Configure Environment

Copy `.env.example` to `.env` at the project root and set your Gemini API key and random secrets:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:
```env
GEMINI_API_KEY=your_real_gemini_api_key_here
```
*(You can also run ECHO first and connect/encrypt your Gemini API key inside **Settings -> Google Gemini API Key Vault**.)*

### 2. Run Both Backend + Web Workspace

From the project root (`C:\Users\Spurge\chatbot\chatbot`):

```powershell
npm run dev
```

- **Full ECHO Workspace**: http://localhost:3000
- **Backend API & OpenAPI Docs**: http://127.0.0.1:8000/docs

### 3. Optional: PostgreSQL + pgvector & Redis

```powershell
docker compose up -d
```
Update `DATABASE_URL=postgresql+asyncpg://echo:echo_password@localhost:5432/echo` in `.env`, then run Alembic migrations:
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

### 4. Deploy as a Single Unified Link on Vercel

Root [vercel.json](vercel.json) configures **Vercel Services** so `web` (`apps/web` at `/`) and `backend` (`backend` at `/api/*` and `/health`) deploy together under **one single project and URL** (while `apps/desktop/src-tauri` remains local-only for Windows desktop builds):

1. Import the repository root (`chatbot`) on Vercel (do **not** split into separate frontend/backend projects—Vercel automatically groups `web` and `backend` via `vercel.json`).
2. `web` declares a Vercel service binding (`BACKEND_URL`) to `backend`, and all browser calls route same-origin through `/api/(.*)` -> `backend`.
3. Add Environment Variables in the Vercel project settings:
   - `GEMINI_API_KEY`: Your Google Gemini API key
   - `ECHO_JWT_SECRET` & `ECHO_ENCRYPTION_KEY`: Random 32+ char secrets
   - `DATABASE_URL`: A hosted PostgreSQL URL (`postgresql+asyncpg://...`, e.g. Neon or Supabase) for persistent production storage
4. Deploy — both the Next.js workspace and FastAPI backend are live on the same single URL!

### 5. Desktop Companion (Tauri 2)

See [docs/desktop-companion.md](docs/desktop-companion.md). Requires Rust (`winget install Rustlang.Rustup`):
```powershell
cd apps\desktop
pnpm install
pnpm dev
```

---

## Automated Tests & Verification

```powershell
npm test
```

Runs:
1. Backend unit & integration tests (`pytest` in `backend/tests/test_echo_backend.py`)
2. Frontend TypeScript typecheck (`tsc --noEmit`) & ESLint (`eslint`)
3. Rust unit tests (`cargo test`) when Rust/Cargo is installed

---

## Project Structure

- `apps/web/` — Next.js 16 workspace, character engine, voice/vision hooks, floating/mini views
- `apps/desktop/` — Tauri 2 Rust desktop wrapper, system tray, global shortcut (`Ctrl+Shift+E`), allowlisted native bridge
- `backend/` — FastAPI server, 20 SQLAlchemy models, Gemini AI layer, Live/TTS/STT voice services, memory & permission engines
- `database/migrations/` — Alembic database migrations
- `assets/` — Character asset manifest & animation state-machine contracts
- `docs/` — Architecture, Gemini integration, character system, desktop companion, and security guides
