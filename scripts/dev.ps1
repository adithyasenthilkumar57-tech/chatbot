Write-Host "Starting ECHO Backend (:8000), Desktop Agent (:8765) & Web Workspace (:3000)..." -ForegroundColor Cyan
$root = Split-Path -Parent $PSScriptRoot

$backendCmd = "Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
$agentPython = if (Test-Path "$root\desktop-agent\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" } else { "$root\backend\.venv\Scripts\python.exe" }
$agentCmd = "Set-Location '$root\desktop-agent'; $agentPython -m uvicorn main:app --host 127.0.0.1 --port 8765"
$webCmd = "Set-Location '$root\apps\web'; pnpm dev"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", $agentCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", $webCmd

Write-Host "Backend API Docs: http://127.0.0.1:8000/api/docs" -ForegroundColor Green
Write-Host "Desktop Agent Health: http://127.0.0.1:8765/health" -ForegroundColor Green
Write-Host "ECHO Workspace: http://localhost:3000" -ForegroundColor Green
