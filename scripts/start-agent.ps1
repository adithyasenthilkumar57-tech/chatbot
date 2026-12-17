$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$agentDir = Join-Path $root "desktop-agent"
$venvPython = Join-Path $agentDir ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
  Write-Host "desktop-agent\.venv not found. Run scripts\setup-windows.ps1 first." -ForegroundColor Red
  exit 1
}
Write-Host "Starting supervised ECHO Local Desktop Agent (auto-recovery enabled)..." -ForegroundColor Cyan
Set-Location $agentDir
& $venvPython supervisor.py
