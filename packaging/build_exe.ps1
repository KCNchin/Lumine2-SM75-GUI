# Build the desktop EXE with PyInstaller.
# Usage: powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
param(
    [string]$Source = (Split-Path -Parent $PSScriptRoot),
    [string]$Python = "",
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$client = Join-Path $Source "client"
if (-not $Python) {
    $candidate = Join-Path $client ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $candidate) { $Python = $candidate } else { $Python = "python" }
}
if (-not (Test-Path -LiteralPath $Python) -and $Python -ne "python") {
    throw "Python not found: $Python"
}
Write-Host "python: $Python"

& $Python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "installing PyInstaller into the client environment"
    & $Python -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller installation failed" }
}

$dist = Join-Path $Source "Lumine2-SM75-GUI\app"
$work = Join-Path $Source "build\pyinstaller"
$spec = Join-Path $Source "build"
New-Item -ItemType Directory -Path $work, $spec, $dist -Force | Out-Null

Push-Location $client
try {
    $arguments = @(
        "--noconfirm", "--windowed", "--uac-admin", "--name", "Lumine2-SM75-GUI",
        "--distpath", $dist, "--workpath", $work, "--specpath", $spec,
        "--add-data", "$(Join-Path $client 'prompts');prompts",
        "--collect-submodules", "lumine2_client",
        "--exclude-module", "tkinter",
        "--exclude-module", "matplotlib",
        (Join-Path $client "desktop.py")
    )
    if ($Clean) { $arguments = @("--clean") + $arguments }
    & $Python -m PyInstaller @arguments
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with $LASTEXITCODE" }
} finally {
    Pop-Location
}

Write-Host "building the client executable"
$clientStage = Join-Path $env:TEMP ("lumine2-client-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $clientStage -Force | Out-Null
Push-Location $client
try {
    $clientArgs = @(
        "--noconfirm", "--console", "--name", "Lumine2-client",
        "--distpath", $clientStage, "--workpath", $work, "--specpath", $spec,
        "--add-data", "$(Join-Path $client 'prompts');prompts",
        "--collect-submodules", "lumine2_client",
        "--exclude-module", "tkinter",
        "--exclude-module", "matplotlib",
        (Join-Path $client "run.py")
    )
    & $Python -m PyInstaller @clientArgs
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller (client) failed with $LASTEXITCODE" }
} finally {
    Pop-Location
}

$clientTarget = Join-Path $dist "client"
if (Test-Path -LiteralPath $clientTarget) {
    Remove-Item -LiteralPath $clientTarget -Recurse -Force
}
New-Item -ItemType Directory -Path $clientTarget -Force | Out-Null
$clientNested = Join-Path $clientStage "Lumine2-client"
if (Test-Path -LiteralPath $clientNested) {
    Get-ChildItem -LiteralPath $clientNested -Force | ForEach-Object {
        Move-Item -LiteralPath $_.FullName -Destination $clientTarget -Force
    }
}
Copy-Item -LiteralPath (Join-Path $client "config.json") -Destination $clientTarget -Force
Remove-Item -LiteralPath $clientStage -Recurse -Force -ErrorAction SilentlyContinue
$clientExe = Join-Path $clientTarget "Lumine2-client.exe"
if (-not (Test-Path -LiteralPath $clientExe)) { throw "client executable missing: $clientExe" }
$clientSize = [math]::Round((Get-Item -LiteralPath $clientExe).Length / 1MB, 1)
Write-Host "built: $clientExe ($clientSize MB)"

# PyInstaller writes a one-folder bundle into a subdirectory; flatten it so the
# release keeps a single predictable app/ folder.  A rebuild leaves the previous
# payload in place, so replace those entries instead of failing on Move-Item.
$nested = Join-Path $dist "Lumine2-SM75-GUI"
if (Test-Path -LiteralPath $nested) {
    foreach ($entry in @("_internal", "Lumine2-SM75-GUI.exe")) {
        $target = Join-Path $dist $entry
        if (Test-Path -LiteralPath $target) {
            Remove-Item -LiteralPath $target -Recurse -Force
        }
    }
    Get-ChildItem -LiteralPath $nested -Force | ForEach-Object {
        Move-Item -LiteralPath $_.FullName -Destination $dist -Force
    }
    Remove-Item -LiteralPath $nested -Recurse -Force -ErrorAction SilentlyContinue
}

# config.json must sit next to the executable: frozen builds read CLIENT_ROOT
# from the exe directory, while prompts are bundled inside the archive.
Copy-Item -LiteralPath (Join-Path $client "config.json") -Destination $dist -Force
Copy-Item -LiteralPath (Join-Path $client "README.zh-CN.md") -Destination $dist -Force

$exe = Join-Path $dist "Lumine2-SM75-GUI.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "expected executable missing: $exe" }
$size = [math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)
Write-Host "built: $exe ($size MB)"
