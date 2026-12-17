# ECHO Testing Strategy & Verified Status

## Run Commands
```powershell
# Full automated test script (desktop-agent + backend + TypeScript + ESLint + Rust if installed)
npm test

# Desktop agent unit/API tests only
.\desktop-agent\.venv\Scripts\python.exe -m pytest desktop-agent/tests/test_desktop_agent.py -v

# Backend regression suite only
Set-Location backend
.\.venv\Scripts\pytest.exe -v

# Frontend checks & production build
Set-Location apps\web
.\node_modules\.bin\tsc.cmd --noEmit
pnpm lint
pnpm build
```

## Latest Verified Status (2026-12-17 Post-Milestone 3 Run)
* Live `supervisor.py` crash-recovery test (`test_supervisor_recovery.py`, isolated temp dir + ephemeral port): **Passed** (killed child PID `17048` → watchdog detected exit code `15`, restarted PID `12612`, verified `/health` `200`, `restart_count=1`, clean shutdown, exit `0`)
* `desktop-agent/tests/test_desktop_agent.py`: **6 passed**, 1 Starlette/httpx deprecation warning (`10.55s`)
* `backend/tests/` (`test_echo_backend.py` + `test_echo_trust_phase2.py`): **38 passed**, 1 Alembic `path_separator` deprecation warning (`153.87s`)
* `apps/web` TypeScript (`tsc --noEmit`): **Passed** (`exit 0`)
* `apps/web` ESLint (`pnpm lint`): **Passed** (`exit 0` after fixing `react-hooks/set-state-in-effect` in `apps/web/app/companion/page.tsx`)
* `apps/web` Next.js production build (`pnpm build`): **Passed** (`Compiled successfully in 9.8s`, TypeScript `50s`, `23/23` static routes)
* `apps/desktop/src-tauri` (`cargo test`): **Not executed / BLOCKED** — `rustup` has no installed toolchain and MSVC C++ Build Tools (`cl.exe` / `link.exe`) are absent
* Real Windows HKCU registry mutation & live visible toast popup: **Not mutated/popped during automated pytest** (registry read verified; toast invocation verified via mocked subprocess env-var contract)
