# Assemble the distributable tree: client source, WSL2 server, packaging, docs.
# Usage: powershell -ExecutionPolicy Bypass -File packaging\assemble.ps1
param(
    [string]$Source = (Split-Path -Parent $PSScriptRoot),
    [string]$Target = (Join-Path (Split-Path -Parent $PSScriptRoot) "Lumine2-SM75-GUI")
)

$ErrorActionPreference = "Stop"
Write-Host "source: $Source"
Write-Host "target: $Target"

# The target is rebuilt from scratch, but its .git must survive: losing it
# would make later git calls fall through to a parent repository.
$gitBackup = $null
if (Test-Path -LiteralPath (Join-Path $Target ".git")) {
    $gitBackup = Join-Path $env:TEMP ("lumine2-git-" + [guid]::NewGuid().ToString("N"))
    Move-Item -LiteralPath (Join-Path $Target ".git") -Destination $gitBackup
    Write-Host "preserving .git during rebuild"
}

if (Test-Path -LiteralPath $Target) {
    Write-Host "cleaning existing target"
    Remove-Item -LiteralPath $Target -Recurse -Force
}
$dirs = @("app", "client", "server", "packaging", "docs", "screenshots", "release")
foreach ($name in $dirs) { New-Item -ItemType Directory -Path (Join-Path $Target $name) -Force | Out-Null }

# --- client source (whitelist; no venv, logs, frames, memory DB) ----------
$clientSource = Join-Path $Source "client"
$clientDest = Join-Path $Target "client"
Copy-Item -Path (Join-Path $clientSource "lumine2_client") -Destination $clientDest -Recurse
Copy-Item -Path (Join-Path $clientSource "prompts") -Destination $clientDest -Recurse
Copy-Item -Path (Join-Path $clientSource "tests") -Destination $clientDest -Recurse
Copy-Item -Path (Join-Path $clientSource "docs") -Destination $clientDest -Recurse
$clientFiles = @(
    "config.json", "pyproject.toml", "README.zh-CN.md", "README.md", "LICENSE",
    "run.py", "desktop.py", "backfill_memory.py", "input_bridge_server.py",
    "install.ps1", "install.sh", "run_gui.ps1", ".gitignore"
)
foreach ($file in $clientFiles) {
    $path = Join-Path $clientSource $file
    if (Test-Path -LiteralPath $path) { Copy-Item -LiteralPath $path -Destination $clientDest }
}

# --- server source --------------------------------------------------------
$serverSource = Join-Path $Source "server"
$serverDest = Join-Path $Target "server"
Get-ChildItem -LiteralPath $serverSource -Force | Where-Object {
    $_.Name -notin @(".venv", ".install-cache", "__pycache__", "build", "dist", "server.jsonl")
} | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $serverDest -Recurse -Force
}
Get-ChildItem -LiteralPath $serverDest -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -LiteralPath $serverDest -Recurse -File |
    Where-Object { $_.Extension -in @(".pyc", ".log") -or $_.Name -eq "server.jsonl" } |
    Remove-Item -Force -ErrorAction SilentlyContinue

# --- packaging + docs -----------------------------------------------------
Copy-Item -Path (Join-Path $PSScriptRoot "*.ps1") -Destination (Join-Path $Target "packaging") -Force
Copy-Item -Path (Join-Path $PSScriptRoot "*.sh") -Destination (Join-Path $Target "packaging") -Force
Copy-Item -Path (Join-Path $PSScriptRoot "*.service") -Destination (Join-Path $Target "packaging") -Force
$docsSource = Join-Path $PSScriptRoot "docs"
if (Test-Path -LiteralPath $docsSource) {
    Copy-Item -Path (Join-Path $docsSource "*") -Destination (Join-Path $Target "docs") -Force
}
$rootSource = Join-Path $PSScriptRoot "root"
if (Test-Path -LiteralPath $rootSource) {
    Copy-Item -Path (Join-Path $rootSource "*") -Destination $Target -Force
}
Copy-Item -LiteralPath (Join-Path $Source "LICENSE") -Destination $Target -Force
foreach ($shot in @("gui-performance-public.png")) {
    $path = Join-Path $Source "sm75-evidence\$shot"
    if (Test-Path -LiteralPath $path) {
        Copy-Item -LiteralPath $path -Destination (Join-Path $Target "screenshots\gui-performance.png")
    }
}

# --- remove caches that may have been copied ------------------------------
Get-ChildItem -LiteralPath $Target -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -LiteralPath $Target -Recurse -File |
    Where-Object { $_.Extension -in @(".pyc", ".log") } |
    Remove-Item -Force -ErrorAction SilentlyContinue

$files = (Get-ChildItem -LiteralPath $Target -Recurse -File).Count
$size = [math]::Round(((Get-ChildItem -LiteralPath $Target -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
if ($gitBackup) {
    Move-Item -LiteralPath $gitBackup -Destination (Join-Path $Target ".git")
    Write-Host "restored .git"
}
Write-Host "assembled: $files files, $size MB"
