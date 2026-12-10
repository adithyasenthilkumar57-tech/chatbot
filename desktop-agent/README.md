# ECHO Local Windows Desktop Agent

The local execution daemon enabling **PROJECT ECHO** to genuinely control authorized Windows operations — file system search/edit/organization, application launching & window management, Playwright/Chromium browser workflows, approved PowerShell/CMD & managed dev servers, screen capture, and hardware telemetry — even when the web UI runs locally or is served separately.

## Quick Setup (Windows)

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
```

Or manually inside `desktop-agent/`:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

## Running Standalone

```powershell
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8765
```

When you run `npm run dev` (root `scripts/dev.mjs`), ECHO automatically launches the **Backend (`:8000`)**, **Desktop Agent (`:8765`)**, and **Next.js Workspace (`:3000`)** together.

## Security Boundaries

- Binds strictly to `127.0.0.1:8765`.
- Rejects untrusted `Origin` headers and requires a locally persisted Bearer token (`data/agent_credentials.json`, ignored by git) or single-use pairing code (`/pair/code` -> `/pair/redeem`).
- Blocks access to `.env`, `.ssh`, `.aws`, `Windows/System32`, and dangerous terminal patterns (`rm -rf`, `del /s`, `format`, `Invoke-Expression`, `-EncodedCommand`, piped/chained commands).
- Enforces `read_only`, `normal`, `sensitive`, and `destructive` action tiers plus an immediate **Emergency Stop** switch (`/emergency-stop`).
- Logs every executed, blocked, or pending confirmation action to `data/agent_audit.db`.
