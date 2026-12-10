# Install the desktop EXE for the current user (no admin required).
# Usage: powershell -ExecutionPolicy Bypass -File packaging\install.ps1
param(
    [string]$Source = (Split-Path -Parent $PSScriptRoot),
    [string]$Destination = (Join-Path $env:LOCALAPPDATA "Lumine2-SM75-GUI")
)

$ErrorActionPreference = "Stop"
$appSource = Join-Path $Source "Lumine2-SM75-GUI\app"
if (-not (Test-Path -LiteralPath $appSource)) {
    $appSource = Join-Path $Source "app"
}
$exe = Join-Path $appSource "Lumine2-SM75-GUI.exe"
if (-not (Test-Path -LiteralPath $exe)) {
    throw "Executable not found. Run packaging\build_exe.ps1 first (looked in $appSource)."
}

Write-Host "installing to $Destination"
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
Copy-Item -Path (Join-Path $appSource "*") -Destination $Destination -Recurse -Force

$target = Join-Path $Destination "Lumine2-SM75-GUI.exe"
$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$shortcut = $shell.CreateShortcut((Join-Path $startMenu "Lumine2-SM75-GUI.lnk"))
$shortcut.TargetPath = $target
$shortcut.WorkingDirectory = $Destination
$shortcut.Description = "Lumine2 SM75 desktop panel"
$shortcut.Save()

$desktop = [Environment]::GetFolderPath("Desktop")
$desktopLink = $shell.CreateShortcut((Join-Path $desktop "Lumine2-SM75-GUI.lnk"))
$desktopLink.TargetPath = $target
$desktopLink.WorkingDirectory = $Destination
$desktopLink.Save()

Write-Host "installed: $target"
Write-Host "shortcuts: Start Menu + Desktop"
Write-Host "next: run the app, open the Environment page and press 重新检测"
