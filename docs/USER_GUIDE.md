# ECHO User Guide (Windows & Web)

## Running ECHO Locally on Windows
1. First-time setup (already completed for `backend\.venv`, `desktop-agent\.venv`, Playwright Chromium, and `apps/web`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
   ```
2. Start Backend (`:8000`), Local Desktop Agent (`:8765`), and Web Workspace (`:3000`) together:
   ```powershell
   npm run dev
   ```
3. Or start the **self-healing background Desktop Agent** standalone (auto-restarts on crash with exponential backoff):
   ```powershell
   npm run dev:agent:supervised
   # or: powershell -ExecutionPolicy Bypass -File scripts\start-agent.ps1
   ```
4. Open `http://localhost:3000`. Visit **Companion** (`/companion`) to inspect live Desktop Agent RAM/CPU/uptime/watchdog restarts, send a native Windows test toast notification, or toggle Windows sign-in startup (`HKCU\Run`, zero admin needed).

## Stopping / Emergency Stop
* Click **Emergency Stop** in the top bar or `/computer` to immediately cancel active autonomous runs, switch policy back to `OBSERVE`, halt managed dev servers, and lock the Desktop Agent until resumed.
* Disable automatic startup anytime on `/companion` (or remove `ECHODesktopAgent` under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`).

## Native Tauri Desktop Shell (Optional Once Rust + MSVC Installed)
```powershell
rustup default stable
cd apps\desktop
pnpm dev
```
* **Close Window** hides ECHO to the system tray while keeping the floating orb and background agent alive.
* **Tray → Quit ECHO** cleanly stops the app and its managed supervisor child process.
* **Global Shortcut:** `Ctrl+Shift+E` toggles the Mini Assistant window.
