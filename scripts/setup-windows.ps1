$ErrorActionPreference = "Stop"

Write-Host "=== PROJECT ECHO — Windows Setup ===" -ForegroundColor Cyan
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (remember to configure GEMINI_API_KEY / GROQ_API_KEY in .env or Settings)." -ForegroundColor Yellow
}

if (-not (Test-Path "backend\.venv")) {
    Write-Host "Creating Python virtual environment for ECHO Backend..." -ForegroundColor Cyan
    python -m venv backend\.venv
}
Write-Host "Installing Backend dependencies..." -ForegroundColor Cyan
& .\backend\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

if (-not (Test-Path "desktop-agent\.venv")) {
    Write-Host "Creating Python virtual environment for ECHO Local Desktop Agent..." -ForegroundColor Cyan
    python -m venv desktop-agent\.venv
}
Write-Host "Installing Local Desktop Agent dependencies..." -ForegroundColor Cyan
& .\desktop-agent\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\desktop-agent\.venv\Scripts\python.exe -m pip install -r desktop-agent\requirements.txt

Write-Host "Installing Chromium runtime for Playwright browser automation..." -ForegroundColor Cyan
& .\desktop-agent\.venv\Scripts\python.exe -m playwright install chromium

if (Get-Command pnpm -ErrorAction SilentlyContinue) {
    Write-Host "Installing Web UI dependencies via pnpm..." -ForegroundColor Cyan
    pnpm --dir apps/web install
} else {
    Write-Host "pnpm not found; skipping frontend install (install pnpm or run npm install in apps/web)." -ForegroundColor Yellow
}

Write-Host "`nSetup complete! Start everything with: npm run dev" -ForegroundColor Green
