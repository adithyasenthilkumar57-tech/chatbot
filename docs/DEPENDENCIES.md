# ECHO Dependencies Inventory

Verified on **2026-12-17** (`Python 3.14.3` on Windows).

## Already Installed — `desktop-agent\.venv` (Isolated Local Agent)
| Package | Version | Purpose |
| --- | --- | --- |
| `fastapi` / `uvicorn` | `0.168.1` / `0.57.0` | Local HTTP API server (`127.0.0.1:8765`) |
| `pydantic` / `pydantic-settings` | `2.14.4` / `2.16.4` | Typed config & request validation |
| `httpx` / `websockets` | `0.29.0` / `17.4` | Backend WebSocket relay & webpage inspect |
| `psutil` | `7.2.2` | CPU, RAM, disk, battery, process monitoring |
| `pillow` / `mss` | `13.0.0` / `10.2.0` | Screenshot capture & resizing |
| `pypdf` | `7.4.0` | PDF text extraction |
| `pywinauto` / `pywin32` / `comtypes` | `0.6.9` / `312` / `1.5.0` | Win32 window listing, focus, minimize/maximize/close |
| `PyAutoGUI` | `0.9.54` | Controlled mouse/keyboard input (failsafe enabled) |
| `playwright` | `1.66.0` | Chromium browser automation (`chromium-1259`, `chromium_headless_shell-1259`, `ffmpeg-1013` cached) |
| `pytest` / `pytest-asyncio` | `9.2.0` / `1.5.0` | Automated desktop-agent tests |

> **Milestone 3 Note:** Added **zero** new pip dependencies. Windows sign-in startup (`HKCU\Run`) uses stdlib `winreg`, toast notifications use native Windows WinRT via PowerShell, and watchdog supervision uses stdlib `subprocess` + existing `httpx` + `psutil`.

## Already Installed — `backend\.venv`
Key packages: `fastapi==0.165.2`, `uvicorn==0.55.0`, `pydantic==2.14.4`, `google-genai==3.7.0`, `sqlalchemy==2.1.10`, `alembic==1.20.1`, `asyncpg==0.32.0`, `aiosqlite==0.22.1`, `argon2-cffi==25.1.0`, `PyJWT==2.15.1`, `cryptography==51.0.1`, `httpx==0.29.0`, `websockets==17.4`, `psutil==7.2.2`, `pillow==13.0.0`, `mss==10.2.0`, `pypdf==7.3.1`, `pywinauto==0.6.9`, `redis==8.2.0`, `reportlab==5.1.3`, `beautifulsoup4==4.15.0`, `dnspython==2.9.2`, `pytest==9.2.0`, `pytest-asyncio==1.5.0`.

## Already Installed — Web (`apps/web/package.json`)
`next@16.5.0`, `react@19.3.1`, `react-dom@19.3.1`, `@supabase/supabase-js@^2.120.0`, `@tauri-apps/api@^2.13.0`, `@rive-app/react-canvas@^4.42.0`, `three@^0.187.0`, `framer-motion@^15.0.1`, `lucide-react@^1.88.0`, `tailwindcss@4.3.3`, `typescript@^5`, `eslint@^10`.

## Missing Host Toolchains & Optional Future Free Dependencies
| Item | Status | Milestone | Notes |
| --- | --- | --- | --- |
| Rust toolchain (`rustup default stable`) | **MISSING** | M2/M3/M9 | `rustup`/`cargo`/`rustc` binaries exist in `C:\Users\Spurge\.cargo\bin`, but zero toolchains are installed |
| Visual Studio C++ Build Tools (`cl.exe` / `link.exe`) | **MISSING** | M2/M3/M9 | Required on Windows to link Tauri 2 native `.exe` |
| `ollama` (optional local LLM) | **MISSING** | M4/M7 | Optional zero-cost offline LLM fallback |
| `tesseract` / `pytesseract` | **MISSING** | M5 | Optional local offline OCR |
| `ffmpeg` on system `PATH` | **MISSING** | M4 | Optional local audio conversion (`playwright` bundles its own private copy) |
| Local wake-word / STT / TTS (`openwakeword`, `vosk`, `faster-whisper`, `sounddevice`, `pyttsx3`, `edge-tts`, `piper`) | **MISSING** | M4 | Evaluate compatibility with Python `3.14` before installing |
