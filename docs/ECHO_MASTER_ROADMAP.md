# ECHO — Master Development Roadmap

**Last reconciled against codebase:** 2026-12-17  
**Repository:** `c:\Users\Spurge\chatbot\chatbot`  
**Primary target:** Personal Windows 10/11 Desktop AI Assistant (Tauri 2 + Python Local Desktop Agent + FastAPI + Next.js)

> Status legend: **COMPLETE** (implemented, connected, tested, verified) · **PARTIAL** (code present, incomplete or missing live test/runtime verification) · **BLOCKED** (waiting on user/admin/external prerequisite) · **PENDING** (not started)

---

## Milestone Status Summary

| Milestone | Title | Status | Key Verification Notes |
| --- | --- | --- | --- |
| M1 | Architecture & Voice Audit | **COMPLETE** | Full codebase audit verified; baseline gaps mapped |
| M2 | Desktop Runtime & Security Hygiene | **PARTIAL** *(Python/Web COMPLETE; Rust compile BLOCKED)* | `desktop-agent\.venv`, Playwright Chromium `v1259`, route/URL/CSP fixes, `dev.mjs`/`test.ps1` verified; `cargo test` blocked on missing Rust toolchain + MSVC C++ Build Tools |
| M3 | Always-On Desktop Assistant | **PARTIAL** *(Agent/Web/Watchdog COMPLETE; Tauri `.exe` BLOCKED)* | `lifecycle.py`, `supervisor.py`, HKCU `Run` toggle, WinRT toast notifications, live `/health/details`, `/companion` controls, keyboard-accessible floating orb, `select` bugfix, Tauri `lib.rs` minimize-to-tray/position-save/supervisor code complete; Rust compilation blocked pending `rustup default stable` + VS C++ Build Tools |
| M4 | Voice Intelligence | **PARTIAL** | Browser Web Speech STT, Gemini `/voice/stt` fallback, Gemini `/voice/tts` + Web Speech TTS + lip-sync work; missing Gemini Live client PCM transport, wake-word (`openwakeword`/`vosk`), background listening, Groq tool-calling, queued spoken progress updates |
| M5 | Windows Computer Control | **PARTIAL** | 10-app allowlist, Win32 window controls, `pyautogui` installed in `desktop-agent\.venv`, `mss` screenshots, CPU/RAM/disk/battery telemetry; missing Start Menu app discovery, `scroll`/`drag_and_drop`, local OCR, clipboard tool, UI Automation element tree |
| M6 | Browser and File Automation | **PARTIAL** | Playwright `1.66.0` + Chromium `160.0.8195.19` ready, safe root file ops, SSRF-guarded webpage inspect; missing multi-tab/download/upload approval flows, dry-run preview UI before `organize_directory`, `.docx`/`.pptx` generation |
| M7 | AI Intelligence and Task Planning | **PARTIAL** | Multi-turn Gemini/Groq chat, strict manual provider/model selection, per-user memory vault, Gemini single-round tool calling, `planner.py` + approval gates; missing Groq tool calling, streaming step progress events, multi-round tool loops, conversation summaries |
| M8 | Advanced Desktop Experience | **PARTIAL** | Official ECHO logo/favicon/manifest, orb + voice wave reactivity, themes, Character Studio, `Ctrl+Shift+E`, desktop quick controls; missing persistent notification center, voice-triggered orb expansion, unified `"Fenrir"`/`"Aoede"` default |
| M9 | Production, Security and Release Readiness | **PENDING** | Needs Rust/MSVC install, Tauri packaging strategy (`frontendDist` vs `next.config.ts`), signed/unsigned Windows NSIS/MSI installer, full E2E cold-start + recovery test, dependency vulnerability review |

---

## Detailed Checklist

### Milestone 3 — Always-On Desktop Assistant
- [x] Fix missing `sqlalchemy.select` import in `backend/app/api/v1/desktop_agent.py` (prevented `NameError` on mutating `/desktop-agent/execute` requests)
- [x] Timing-safe token/secret comparison (`secrets.compare_digest` / `hmac.compare_digest`)
- [x] Block `get-content` from `desktop-agent/terminal.py` allowlist (prevents `.env` read bypass)
- [x] Enforce strict `https://` + public-host check in `desktop-agent/browser.py:open_website()`
- [x] Implement `desktop-agent/lifecycle.py` (Windows `HKCU\Run` startup toggle without admin, WinRT toast notifications without extra pip packages, live CPU/RAM/uptime/watchdog metrics)
- [x] Implement `desktop-agent/supervisor.py` (self-healing background watchdog with `/health` polling, bounded exponential backoff, restart cap, rotating logs, recovery toast)
- [x] Expose `/health/details`, `/notify`, `/startup` on Desktop Agent (`:8765`) and Backend relay (`/api/v1/desktop-agent/*`)
- [x] Wire real startup toggle, health metrics card, and test toast button on `/companion`
- [x] Add keyboard accessibility & `Escape` dismiss to `FloatingCompanionWidget.tsx`
- [x] Add `scripts/start-agent.ps1` and `npm run dev:agent:supervised`
- [x] Implement `CloseRequested` minimize-to-tray, `floating_state.json` position save/restore, managed supervisor spawn/stop, and restart menu item in `apps/desktop/src-tauri/src/lib.rs`
- [ ] **BLOCKED:** Compile and run `cargo test` + launch native Tauri desktop `.exe` (requires installing `rustup default stable` + Visual Studio C++ Build Tools)

### Upcoming Milestones
- **Milestone 4 (Voice Intelligence):** Complete Gemini Live PCM audio capture/playback in `useVoicePipeline.ts`, add local wake-word worker (`desktop-agent/voice_listener.py`) using lightweight free offline detector (`openwakeword` or `vosk`), unify default voice (`Fenrir`), and add speech queue for progress updates.
- **Milestone 5 (Windows Computer Control):** Add safe Start Menu/app discovery, `scroll` & `drag_and_drop` in `computer.py`, `pywinauto` UI element inspection, clipboard read/write tool (permission-gated), local OCR (Tesseract/Windows OCR).
- **Milestone 6 (Browser & File Automation):** Add Playwright workflow step hardening (multi-tab, download/upload confirmation), dry-run preview modal for `organize_directory`, `.docx`/`.pptx` generation.
- **Milestone 7 (AI Intelligence & Task Planning):** Add OpenAI-compatible tool-calling support to `GroqClientService`, streaming SSE progress events in `planner.py`, multi-round tool loops, conversation summarization, voice-confirmed approvals.
- **Milestone 8 (Advanced Desktop Experience):** Notification center, unified character/voice defaults, orb expansion on wake/notifications, theme polish.
- **Milestone 9 (Production & Release Readiness):** Resolve `tauri.conf.json` `frontendDist` vs Next.js SSR architecture, build NSIS/MSI Windows installer, audit dependencies (`pip-audit`/`pnpm audit`), run full recovery & E2E verification.
