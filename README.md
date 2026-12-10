# ECHO — Living AI Companion

**Tagline:** *Your AI Companion. Always Here.*

ECHO is a full-stack personal AI companion built with **Google Gemini**, **FastAPI**, **Next.js (React 19 + TypeScript + Tailwind v4)**, **Three.js 3D + Interactive 2D Character Animation**, and **Tauri 2 (Rust)** for an always-on-top desktop companion.

---

## Core Capabilities

1. **Three Connected Experiences**:
   - **Floating Desktop Companion** (`/floating` & Tauri transparent always-on-top window)
   - **Mini Assistant Window** (`/mini` & interactive companion drawer)
   - **Full ECHO Workspace** (Home, Companion, Chat, Voice, Computer Control, Tasks, Projects, Files, Memory, Knowledge Base, Character Studio, Integrations & Permissions, Settings)
2. **Official Male ECHO Character Engine (`Three.js 3D` + `2D Vector` + `Rive`)**:
   - Single consistent original male ECHO character across every surface (Dashboard, Chat, Floating Companion, Mini Assistant, Voice, Login, Register, Studio)
   - Layered dark-navy hair, violet-blue eyes, oversized black futuristic hoodie with glowing electric-blue `"E"` logo, headphones, and `"E"` pendant
   - Supports 17+ expressive states (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `EXECUTING`, `HAPPY`, `EXCITED`, `CURIOUS`, `CONFUSED`, `SURPRISED`, `SERIOUS`, `FOCUSED`, `SAD`, `LAUGHING`, `NOTIFICATION`, `SLEEPING`, `ERROR`) plus `.glb`/`.gltf` morph-target lip-sync
3. **Modular AI Brain & 7 Operational Modes**:
   - Primary **Google Gemini** SDK (`google-genai`) streaming, multimodal screen vision, Gemini Live voice WebSockets, TTS (`Fenrir` default), and STT
   - Modular OpenAI-compatible provider support for Ollama / LM Studio / custom fine-tuned models
   - 7 Adaptive Modes (`general`, `developer`, `system`, `study`, `research`, `productivity`, `creative`) with auto-detection
4. **Windows Computer Control, Autonomous Task Planner & RAG**:
   - Real hardware telemetry (CPU, RAM, storage, battery, network, volume, brightness), open-window management, allowlisted app launching, PDF/document reader, and multi-step autonomous planner with Emergency Stop
   - Google Sheets CSV sync, PDF/Markdown RAG ingestion, semantic retrieval, and OpenAI JSONL fine-tuning dataset export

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

### 2. Run Backend + Local Desktop Agent + Web Workspace

First-time Windows setup (installs Backend, Desktop Agent, Chromium, and Web dependencies):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
```

From the project root (`C:\Users\Spurge\chatbot\chatbot`):

```powershell
npm run dev
```

- **Full ECHO Workspace**: http://localhost:3000
- **Backend API & OpenAPI Docs**: http://127.0.0.1:8000/api/docs
- **Local Desktop Agent Health**: http://127.0.0.1:8765/health
- See [Desktop Agent Architecture](docs/desktop-agent.md) for security boundaries and pairing details.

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
