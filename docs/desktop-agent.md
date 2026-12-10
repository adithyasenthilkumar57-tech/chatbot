# ECHO Local Windows Desktop Agent Architecture

PROJECT ECHO connects three isolated but coordinated layers:

```text
Web UI (:3000)  <-->  FastAPI AI Backend (:8000)  <--WebSocket-->  Windows Desktop Agent (:8765)  <-->  Windows OS
```

## Capabilities & Risk Tiers

| Tier | Actions | Behavior |
|---|---|---|
| `read_only` | System telemetry, running processes, open windows, file/content search, file read, project inspect, dev logs | Runs immediately when permitted |
| `normal` | Launch allowlisted apps (`chrome`, `edge`, `vscode`, `antigravity`, `notepad`, `calculator`, `explorer`, `terminal`), open URLs, Google search, create folders/files | Allowed under active mode (`assist`/`execute`) |
| `sensitive` | Rename/move/organize files, close windows, approve single terminal commands (`git`, `python`, `pytest`, `npm`, `pnpm`), start dev server, mouse/keyboard actions, Playwright browser steps | Always queued behind explicit user confirmation unless pre-approved |
| `destructive` | Delete files | Requires explicit user confirmation (`confirmed=true`) and is blocked outside approved folders |

## Protected Paths & Commands

- Reads/writes to `.env`, `.ssh`, `.aws`, `Windows/System32`, and `agent_credentials.json` are strictly blocked.
- Chained shells (`&&`, `||`, `;`, `$()`, `|`), `rm -rf`, `del /s`, `format`, `shutdown`, and `Invoke-Expression` are blocked at validation time.
- Triggering **Emergency Stop** immediately cancels backend plans, sets backend mode back to `observe`, stops managed dev servers, and halts the Desktop Agent until resumed.
