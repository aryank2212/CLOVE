# Starts CLOVE when you sign in to Windows, with no console window: a shortcut in your Startup folder that runs
# CLOVE in the background (pythonw). Also puts a CLOVE shortcut in the Start menu.
#   scripts\install_autostart.ps1            install (it starts at the next sign-in)
#   scripts\install_autostart.ps1 -Now       ...and start it now
#   scripts\install_autostart.ps1 -Remove    remove the Startup shortcut
param([switch]$Now, [switch]$Remove)
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$startup = [Environment]::GetFolderPath("Startup")
$menu = Join-Path ([Environment]::GetFolderPath("Programs")) "CLOVE.lnk"
$link = Join-Path $startup "CLOVE.lnk"
if ($Remove) { Remove-Item -Force -ErrorAction SilentlyContinue $link; Write-Host "Removed: CLOVE no longer starts with Windows."; exit 0 }
$pyw = Join-Path $dir ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pyw)) { throw "Set CLOVE up first (install.ps1): $pyw is missing" }
$shell = New-Object -ComObject WScript.Shell
foreach ($pair in @(@($link, "agent.py --background"), @($menu, "agent.py"))) {
    $s = $shell.CreateShortcut($pair[0])
    $s.TargetPath = $pyw
    $s.Arguments = $pair[1]
    $s.WorkingDirectory = $dir
    $s.Description = "CLOVE voice assistant"
    $s.Save()
}
Write-Host "Installed: CLOVE starts when you sign in, and is in the Start menu."
if ($Now) { Start-Process -FilePath $pyw -ArgumentList "agent.py", "--background" -WorkingDirectory $dir; Write-Host "CLOVE is running." }
