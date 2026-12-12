# One-time: put the Clove Hands extension into Chrome (or Edge: install_extension.ps1 -Edge). Chrome never lets a
# program install an unpacked extension silently, so this opens the page and copies the folder path.
param([switch]$Edge)
$here = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
# The permanent folder (kept equal to this checkout's extension by CLOVE itself), as on Linux
$dir = Join-Path $env:USERPROFILE ".local\share\clove\chrome_extension"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
foreach ($f in "manifest.json", "background.js", "lib.js", "popup.js", "popup.html", "wake.js") {
    Copy-Item -Force (Join-Path $here "chrome_extension\$f") $dir
}
Set-Clipboard -Value $dir
if ($Edge) { Start-Process "microsoft-edge:edge://extensions" }
else {
    $chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
                "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($chrome) { Start-Process $chrome "chrome://extensions" } else { Write-Host "Open chrome://extensions in Chrome." }
}
Write-Host @"
In the page that just opened:
  1. Turn on "Developer mode" (top right)
  2. Click "Load unpacked"
  3. (If Chrome says it is already installed from another folder, click Remove on the old Clove Hands first)
  4. Choose this folder (the path is on your clipboard):  $dir
The extension icon then shows "ON" whenever CLOVE is running.
"@
