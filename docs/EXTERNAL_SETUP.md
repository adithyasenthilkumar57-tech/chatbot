# ECHO External Setup & Manual Prerequisites

Never paste secret API keys into chat. Configure all secrets privately in `.env` or Vercel Environment Variables.

## 1. Mandatory for Native Windows Desktop App Compilation (Tauri 2)
* **Issue:** `cargo test` and `tauri build` cannot run yet because no Rust toolchain or MSVC C++ linker is installed.
* **Cost:** Free.
* **Action (requires user / administrator prompt on Windows):**
  1. Install **Visual Studio 2022 Build Tools** (Desktop development with C++ workload):  
     https://visualstudio.microsoft.com/visual-cpp-build-tools/  
     Or via winget:
     ```powershell
     winget install Microsoft.VisualStudio.2022.BuildTools --override "--passive --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
     ```
  2. Configure Rust stable toolchain:
     ```powershell
     rustup default stable
     ```
  3. Verify compilation:
     ```powershell
     cd apps\desktop\src-tauri
     cargo test
     ```

## 2. Optional Cloud AI Keys (`.env` / Vercel Production)
| Variable | Purpose | Optional? | Official Link | Free Alternative |
| --- | --- | --- | --- | --- |
| `GEMINI_API_KEY` | Google Gemini chat, Live voice WS, TTS/STT, vision | Optional (present in local `.env`) | https://aistudio.google.com/ | Local Ollama / browser Web Speech API |
| `GROQ_API_KEY` | Groq Cloud chat (`openai/gpt-oss-120b` default) | Optional (**missing in local `.env`**) | https://console.groq.com/keys | Use Gemini or local Ollama |
| `OLLAMA_BASE_URL` | Local LLM fallback (`http://localhost:11434`) | Optional | https://ollama.com/ | Gemini / Groq |

## 3. Supabase Auth & PostgreSQL
| Variable | Purpose | Local `.env` Status |
| --- | --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` / `SUPABASE_URL` | Supabase project URL | Present |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` / `SUPABASE_PUBLISHABLE_KEY` | Public anon/publishable key | Present |
| `DATABASE_URL` | PostgreSQL (`asyncpg`) or SQLite fallback | Present |
| `SUPABASE_SERVICE_ROLE_KEY` | Optional private server-side storage | Missing (optional) |

## 4. Desktop Agent Relay Variables (Optional for Localhost, Required for Remote)
| Variable | Purpose | Status |
| --- | --- | --- |
| `ECHO_DESKTOP_AGENT_URL` | Local agent HTTP URL (defaults to `http://127.0.0.1:8765`) | Optional |
| `ECHO_BACKEND_AGENT_SECRET` | Shared secret authenticating desktop-agent ↔ backend WebSocket | Optional on loopback; **mandatory** for remote backends |
| `ECHO_AGENT_PAIR_CODE` | Single-use pairing code issued by `/api/v1/desktop-agent/pair` | Optional |

## 5. Google Sheets Logging (Optional)
| Variable | Status |
| --- | --- |
| `GOOGLE_SHEETS_WEB_APP_URL` | Present in local `.env` |
| `GOOGLE_SHEETS_SHARED_SECRET` | Present in local `.env` |

## 6. Windows Code Signing (Optional)
* Unsigned NSIS/MSI Windows installers work locally for personal use, though Windows SmartScreen may show *"Unknown publisher"* warning until signed with a paid EV/OV certificate.
