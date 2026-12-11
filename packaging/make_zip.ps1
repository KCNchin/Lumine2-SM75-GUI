# Zip the release tree and write a SHA256 file.
# Usage: powershell -ExecutionPolicy Bypass -File packaging\make_zip.ps1 -Version 0.1.0
param(
    [string]$Source = (Split-Path -Parent $PSScriptRoot),
    [string]$Version = "0.1.0"
)

$ErrorActionPreference = "Stop"
$root = Join-Path $Source "Lumine2-SM75-GUI"
$exe = Join-Path $root "app\Lumine2-SM75-GUI.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "build the EXE first: $exe" }

$release = Join-Path $root "release"
New-Item -ItemType Directory -Path $release -Force | Out-Null
$name = "Lumine2-SM75-GUI-v$Version-win64.zip"
$zip = Join-Path $release $name
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }

# Exclude local state that must never ship.
$exclude = @("gui_settings.json", "memory", "execution_data", ".venv", "__pycache__")
$staging = Join-Path $env:TEMP ("lumine2-zip-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $staging | Out-Null
try {
    Copy-Item -Path $root -Destination $staging -Recurse -Force
    $copy = Join-Path $staging "Lumine2-SM75-GUI"
    foreach ($item in $exclude) {
        Get-ChildItem -LiteralPath $copy -Recurse -Force -Filter $item -ErrorAction SilentlyContinue |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    }
    # Never ship the release repository's history or local git metadata.
    foreach ($repoMeta in @(".git", ".github")) {
        $meta = Join-Path $copy $repoMeta
        if (Test-Path -LiteralPath $meta) {
            Remove-Item -LiteralPath $meta -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    Get-ChildItem -LiteralPath (Join-Path $copy "release") -File -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    Compress-Archive -Path $copy -DestinationPath $zip -CompressionLevel Optimal
} finally {
    Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
}

$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower()
$size = [math]::Round((Get-Item -LiteralPath $zip).Length / 1MB, 1)
Set-Content -LiteralPath ("$zip.sha256") -Value "$hash  $name" -Encoding ascii
Write-Host "zip:  $zip ($size MB)"
Write-Host "sha256: $hash"
