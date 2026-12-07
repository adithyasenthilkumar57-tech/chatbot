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
