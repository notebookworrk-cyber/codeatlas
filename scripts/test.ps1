#requires -Version 5.1
<#
.SYNOPSIS
  Run backend tests/lint/typecheck and frontend typecheck/lint/tests/build.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Venv = Join-Path $Backend '.venv'
$VenvPython = Join-Path $Venv 'Scripts\python.exe'

if (-not (Test-Path $VenvPython)) { throw "Run scripts\setup.ps1 first." }

function Invoke-Checked {
    param([string]$Name, [scriptblock]$Command)
    Write-Output "== $Name =="
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Name failed (exit $LASTEXITCODE)." }
}

Push-Location $Backend
try {
    Invoke-Checked 'Backend: pytest' { & $VenvPython -m pytest }
    Invoke-Checked 'Backend: ruff' { & (Join-Path $Venv 'Scripts\ruff.exe') check app tests }
    Invoke-Checked 'Backend: mypy' { & (Join-Path $Venv 'Scripts\mypy.exe') app }
}
finally { Pop-Location }

Push-Location $Frontend
try {
    Invoke-Checked 'Frontend: typecheck' { npm run typecheck }
    Invoke-Checked 'Frontend: lint' { npm run lint }
    Invoke-Checked 'Frontend: test' { npm test }
    Invoke-Checked 'Frontend: build' { npm run build }
}
finally { Pop-Location }

Write-Output 'All checks passed.'
