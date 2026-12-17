# Security & Privacy Architecture

## Core Guarantees

1. **Zero Client-Side API Secrets**: `GEMINI_API_KEY` lives exclusively in backend environment config or Fernet-encrypted database columns (`user_settings.encrypted_gemini_api_key`). Logs automatically redact API keys and tokens.
2. **Authentication & User Isolation**: Passwords hashed via Argon2id (`argon2-cffi`). Sessions issued as HS256 JWTs (`HttpOnly` cookie + Bearer). Every resource query enforces `user_id == current_user.id`.
3. **Computer Assistance Governance**:
   - **OBSERVE**: Read permitted workspace/task context only.
   - **ASSIST**: Proposes tasks, reminders, or actions into `action_approvals` awaiting explicit human confirmation.
   - **EXECUTE**: Runs allowlisted actions within sandboxed per-user directories (`backend/data/storage/users/<id>/workspace`) or allowlisted native apps (`notepad`, `calculator`, `explorer`, `vscode`). Arbitrary shell execution is never permitted.
4. **Prompt Injection Isolation**: Untrusted document uploads and read workspace text are wrapped in `<untrusted_data source="...">...</untrusted_data>` with explicit system rules treating contents strictly as inert data.
5. **Memory & Sensor Privacy**:
   - Microphone & Screen capture default to `OFF` and display clear active indicators when running.
   - Wake-word is disabled by default.
   - Memory stores reject credentials/passwords/API keys (`contains_sensitive_secret`).
   - Users can pause, edit, delete, export (JSON), or erase their entire account anytime.
6. **Milestone 2 & 3 Desktop Security Hardening**:
   - Removed JS `eval()` route interpolation in `apps/desktop/src-tauri/src/lib.rs` in favor of allowlisted `sanitize_workspace_route()` + native `WebviewWindow::navigate()`.
   - Replaced `cmd /C start` in `permissions.rs` with Win32 `ShellExecuteW`, enforcing `https://`, blocking embedded credentials, and rejecting loopback/private/link-local/metadata IPs.
   - Hardened Tauri CSP (`default-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, scoped `connect-src` / `img-src`).
   - Fixed missing `sqlalchemy.select` import in `backend/app/api/v1/desktop_agent.py` (prevented unhandled `NameError` on mutating execute requests).
   - Switched token/secret checks to constant-time `secrets.compare_digest` (`desktop-agent/security.py`) and `hmac.compare_digest` (`backend/app/api/v1/desktop_agent.py`).
   - Removed `get-content` from `desktop-agent/terminal.py` allowlist (prevents reading `.env` bypassing `validate_safe_path`).
   - Enforced strict `https://` + public-host check in `desktop-agent/browser.py:open_website()`.
   - Native Windows toast notifications pass title/message strictly via environment variables + `[System.Security.SecurityElement]::Escape`, never string-interpolating untrusted input into PowerShell commands.
