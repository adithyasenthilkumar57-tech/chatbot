# ECHO Development Log

## 2026-12-17 — Read-Only Audit & Milestone 3 Implementation
- **Audit Summary:**
  - Verified repo tree, git status (`be23a83 phase 1` committed; brand logo/favicon/M2 changes uncommitted and preserved intact).
  - Discovered real bug in `backend/app/api/v1/desktop_agent.py:323` (missing `from sqlalchemy import select`).
  - Identified timing-unsafe secret/token comparisons (`desktop-agent/security.py`, `backend/app/api/v1/desktop_agent.py`).
  - Identified `get-content` inside `desktop-agent/terminal.py` allowlist (could read `.env` bypassing `validate_safe_path`).
  - Identified `open_website()` in `desktop-agent/browser.py` accepting `http://` and private hosts instead of matching `permissions.rs` strict `https://` + SSRF checks.
  - Verified missing host tools: Rust toolchain (`rustup default stable`), MSVC C++ Build Tools, `ollama`, `tesseract`, system `ffmpeg`, local voice packages.
  - Baseline tests verified: **5 passed** (`desktop-agent`), **37 passed** (`backend`), `tsc --noEmit` & `pnpm lint` passed.
- **Milestone 3 Changes Implemented:**
  - Added `desktop-agent/lifecycle.py` (HKCU `Run` startup toggle, WinRT toast notifications, live process/host health metrics, supervisor state reader).
  - Added `desktop-agent/supervisor.py` (background health-polling watchdog with bounded exponential backoff, restart cap, rotating logs, recovery toast).
  - Fixed `backend/app/api/v1/desktop_agent.py` (`select` import + `hmac.compare_digest` + `/health`, `/notify`, `/startup` relay endpoints).
  - Hardened `desktop-agent/security.py` (`secrets.compare_digest`), `desktop-agent/terminal.py` (removed `get-content`), `desktop-agent/browser.py` (strict `https://` + public-host check in `open_website()`).
  - Updated `desktop-agent/permissions.py`, `desktop-agent/main.py`, `desktop-agent/websocket_manager.py`.
  - Wired real startup toggle, live health/watchdog card, and test toast notification into `apps/web/app/companion/page.tsx` and `apps/web/services/api.ts`; added keyboard accessibility (`role`, `tabIndex`, `aria-label`, `Escape`, focus-visible ring) to `FloatingCompanionWidget.tsx`.
  - Added `scripts/start-agent.ps1` and `dev:agent:supervised` script in `package.json`.
  - Updated `apps/desktop/src-tauri/src/lib.rs` with `CloseRequested` minimize-to-tray, `floating_state.json` position save/restore, tray menu controls (`toggle_always_on_top`, `restart_agent`), and managed Python supervisor child lifecycle. *(Rust compile verification remains **BLOCKED** pending Rust + MSVC installation.)*
  - Created `docs/ECHO_MASTER_ROADMAP.md`, `docs/DEPENDENCIES.md`, `docs/EXTERNAL_SETUP.md`, `docs/TESTING.md`, `docs/USER_GUIDE.md`, `docs/DEVELOPMENT_LOG.md`, and updated `docs/architecture.md` and `docs/security-and-privacy.md`.
