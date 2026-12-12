# Builds CLOVE's Windows installer and zip into dist\:  powershell -File packaging\build-windows.ps1 -Version 0.3.0
# Needs: git, Inno Setup 6 (winget install JRSoftware.InnoSetup), and for Clove Notch: Rust and Node.
# -SkipNotch packages without the notch (install.ps1 then offers to build it on the PC).
param([Parameter(Mandatory)][string]$Version, [switch]$SkipNotch)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
Remove-Item -Recurse -Force build\stage -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force build\stage, build\notch, dist | Out-Null

# Only what git tracks, so your own .env, tasks and logs never end up in the installer.
git archive --format=zip -o build\src.zip HEAD assistant LICENSE README.md install.ps1
Expand-Archive -Force build\src.zip build\stage
Remove-Item -Recurse -Force build\stage\assistant\tests

if (-not $SkipNotch -and -not (Test-Path build\notch\clove-notch.exe)) {
    Push-Location notch
    npm ci --no-audit --no-fund
    npx tauri build --no-bundle
    Pop-Location
    Copy-Item notch\target\release\clove-notch.exe, notch\target\release\clove-notch-hook.exe build\notch\
}
if (Test-Path build\notch\clove-notch.exe) {
    New-Item -ItemType Directory -Force build\stage\bin | Out-Null
    Copy-Item build\notch\*.exe build\stage\bin\
}

# The zip: unzip anywhere and run install.ps1 (for people who'd rather not run an installer).
Compress-Archive -Force build\stage\* "dist\CLOVE-$Version-windows-x64.zip"

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 isn't installed: winget install JRSoftware.InnoSetup" }
& $iscc "/DMyVersion=$Version" packaging\windows\clove.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Get-ChildItem dist
