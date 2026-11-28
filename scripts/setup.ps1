#requires -Version 5.1
<#
.SYNOPSIS
  Create backend virtualenv, install pinned dependencies, install frontend deps.
.NOTES
  Does not install anything into an analyzed repository. No paid services.
#>
[CmdletBinding()]
param(
    [string]$Python = $env:CODEATLAS_PYTHON
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Venv = Join-Path $Backend '.venv'

function Test-PythonRuntime {
    param([string]$Exe)
    if (-not $Exe) { return $false }
    if ($Exe -match '\.exe$' -and -not (Test-Path $Exe)) { return $false }
    try {
        & $Exe -c "import encodings, sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    }
    catch { return $false }
}

function Resolve-Python {
    param([string]$Requested)
    $candidates = New-Object System.Collections.Generic.List[string]

    if ($Requested) { $candidates.Add($Requested) }

    # uv-managed CPython installations
    $uvRoot = Join-Path $env:USERPROFILE 'AppData\Roaming\uv\python'
    if (Test-Path $uvRoot) {
        Get-ChildItem -Path $uvRoot -Filter 'python.exe' -Recurse -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending |
            ForEach-Object { $candidates.Add($_.FullName) }
    }

    # common launcher + PATH
    $candidates.Add('py -3.12')
    $candidates.Add('py -3.13')
    $candidates.Add('py -3.11')
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCmd) { $candidates.Add($pythonCmd.Source) }

    foreach ($candidate in $candidates) {
        if ([string]::IsNullOrWhiteSpace($candidate)) { continue }
        # `py -3.12` style entries -> resolve to an actual python.exe
        if ($candidate -match '^py ') {
            $parts = $candidate -split ' ', 2
            try {
                $resolved = & $parts[0] $parts[1] -c 'import sys; print(sys.executable)' 2>$null
                if (($LASTEXITCODE -eq 0) -and $resolved) { return "$resolved".Trim() }
            }
            catch { }
            continue
        }
        if (Test-PythonRuntime $candidate) { return $candidate }
    }

    throw "No working Python 3.11+ found. Set CODEATLAS_PYTHON to a python.exe. (The Python 3.11 on PATH is missing its standard library.)"
}

Write-Output "Resolving Python..."
$PythonExe = Resolve-Python -Requested $Python
Write-Output "Using Python: $PythonExe"

Write-Output "Creating virtualenv at $Venv"
& $PythonExe -m venv $Venv
$VenvPython = Join-Path $Venv 'Scripts\python.exe'
$VenvPip = Join-Path $Venv 'Scripts\pip.exe'

& $VenvPython -m pip install --upgrade pip
& $VenvPip install -r (Join-Path $Backend 'requirements.lock.txt')

Write-Output "Applying database migrations..."
$env:CODEATLAS_DATA_DIR = if ($env:CODEATLAS_DATA_DIR) { $env:CODEATLAS_DATA_DIR } else { Join-Path $env:LOCALAPPDATA 'CODEATLAS' }
Push-Location $Backend
try {
    & (Join-Path $Venv 'Scripts\alembic.exe') upgrade head
}
finally { Pop-Location }

Write-Output "Installing frontend dependencies..."
Push-Location $Frontend
try {
    npm ci
}
finally { Pop-Location }

Write-Output "Setup complete. Run scripts\dev.ps1 to start."
