$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "[1/4] Running Local Desktop Agent Pytest Suite..." -ForegroundColor Cyan
Set-Location $root
$agentPython = ".\desktop-agent\.venv\Scripts\python.exe"
if (-not (Test-Path $agentPython)) {
  Write-Host "desktop-agent\.venv not found; run scripts\setup-windows.ps1 first." -ForegroundColor Red
  exit 1
}
& $agentPython -m pytest desktop-agent/tests/test_desktop_agent.py -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[2/4] Running Backend Pytest Suite..." -ForegroundColor Cyan
Set-Location "$root\backend"
.\.venv\Scripts\pytest.exe -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/4] Running Frontend TypeScript Check & ESLint..." -ForegroundColor Cyan
Set-Location "$root\apps\web"
.\node_modules\.bin\tsc.cmd --noEmit
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
pnpm lint
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[4/4] Checking Rust Desktop Toolchain..." -ForegroundColor Cyan
if (-not (Get-Command cargo -ErrorAction SilentlyContinue) -and (Test-Path "$env:USERPROFILE\.cargo\bin\cargo.exe")) {
  $env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
}

$hasRustToolchain = $false
if (Get-Command rustup -ErrorAction SilentlyContinue) {
  $toolchains = cmd /c "rustup toolchain list 2>nul"
  if ($toolchains -match "default") {
    $hasRustToolchain = $true
  }
}

if ($hasRustToolchain) {
  Set-Location "$root\apps\desktop\src-tauri"
  cargo test
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
  Write-Host "Rust default toolchain not configured; run 'rustup default stable' to compile Tauri desktop." -ForegroundColor Yellow
}

Write-Host "All available checks passed!" -ForegroundColor Green
