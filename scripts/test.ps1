$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "[1/3] Running Backend Pytest Suite..." -ForegroundColor Cyan
Set-Location "$root\backend"
.\.venv\Scripts\pytest.exe -v

Write-Host "[2/3] Running Frontend TypeScript Check & ESLint..." -ForegroundColor Cyan
Set-Location "$root\apps\web"
.\node_modules\.bin\tsc.cmd --noEmit
pnpm lint

Write-Host "[3/3] Checking Rust Desktop Toolchain..." -ForegroundColor Cyan
if (Get-Command cargo -ErrorAction SilentlyContinue) {
  Set-Location "$root\apps\desktop\src-tauri"
  cargo test
} else {
  Write-Host "Rust/Cargo not installed on PATH; skipping native Tauri compile test." -ForegroundColor Yellow
}

Write-Host "All available checks passed!" -ForegroundColor Green
