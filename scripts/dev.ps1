Write-Host "Starting ECHO Backend (FastAPI) & Web Workspace (Next.js)..." -ForegroundColor Cyan
$root = Split-Path -Parent $PSScriptRoot

$backendCmd = "Set-Location '$root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload"
$webCmd = "Set-Location '$root\apps\web'; pnpm dev"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", $webCmd

Write-Host "Backend: http://127.0.0.1:8000/docs" -ForegroundColor Green
Write-Host "Workspace: http://localhost:3000" -ForegroundColor Green
