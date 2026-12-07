# ECHO Desktop Companion (Tauri 2)

## Architecture

`apps/desktop` wraps the ECHO Next.js frontend into three synchronized native desktop windows:

1. **Floating Companion (`floating`)**: Transparent, frameless, always-on-top, skip-taskbar draggable character widget (`/floating`).
2. **Mini Assistant (`mini`)**: Compact frameless popup assistant (`/mini`) opened when clicking the character, tray icon, or pressing `Ctrl+Shift+E`.
3. **Full Workspace (`main`)**: Standard full desktop window (`/`) sharing the same backend session.

## System Tray & Shortcuts

- Left-click Tray Icon: Toggles Mini Assistant.
- Tray Menu: *Show Floating Companion*, *Open Mini Assistant*, *Open Full Workspace*, *Quit ECHO*.
- Global Hotkey: `Ctrl+Shift+E` toggles Mini Assistant.

## Building & Running on Windows

Prerequisites:
- Node.js 20+ & `pnpm`
- Rust toolchain (`rustup` / `cargo`) — install via `winget install Rustlang.Rustup`
- Visual Studio C++ Build Tools & WebView2 Runtime

Run dev mode (start backend + web first, then Tauri):
```powershell
cd apps/desktop
pnpm install
pnpm dev
```
