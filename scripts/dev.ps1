#requires -Version 5.1
<#
.SYNOPSIS
  Start backend (127.0.0.1:8000) and frontend (127.0.0.1:5173).
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvPython = Join-Path $Backend '.venv\Scripts\python.exe'

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtualenv not found. Run scripts\setup.ps1 first."
}

$backendProcess = Start-Process -FilePath $VenvPython `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000' `
    -WorkingDirectory $Backend -NoNewWindow -PassThru

Write-Output "Backend started (PID $($backendProcess.Id))."
Write-Output "Backend:  http://127.0.0.1:8000   Docs: http://127.0.0.1:8000/docs"
Write-Output "Frontend: http://127.0.0.1:5173"

try {
    Push-Location $Frontend
    npm run dev
}
finally {
    Pop-Location
    if ($backendProcess -and -not $backendProcess.HasExited) {
        Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue
    }
}
