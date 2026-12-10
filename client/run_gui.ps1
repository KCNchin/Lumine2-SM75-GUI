param([switch]$Admin)
$ErrorActionPreference = 'Stop'
$client = Split-Path -Parent $MyInvocation.MyCommand.Path

function Test-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if ($Admin -and -not (Test-Admin)) {
    $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-Admin')
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $arguments
    exit
}

$python = Join-Path $client '.venv\Scripts\python.exe'
$pythonw = Join-Path $client '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw "Client virtual environment not found: $python. Run install.ps1 first."
}

& $python -c "import PySide6" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing the desktop GUI dependency (PySide6)...'
    & $python -m pip install -e ($client + '[gui]')
    if ($LASTEXITCODE -ne 0) {
        throw 'PySide6 installation failed.'
    }
}

Start-Process -FilePath $pythonw -ArgumentList @((Join-Path $client 'desktop.py')) -WorkingDirectory $client
