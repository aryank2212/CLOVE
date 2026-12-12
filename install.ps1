# CLOVE installer for Windows 10 and 11. Run it from the CLOVE folder, in PowerShell:
#     powershell -ExecutionPolicy Bypass -File .\install.ps1
# It sets up the assistant (a Python environment and your settings), then offers start-at-login, the Chrome
# extension and Clove Notch. Nothing needs administrator rights. It asks before installing anything with winget.
# Safe to run again: it keeps your settings and skips what is already done.
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$app = Join-Path $here "assistant"
function Bold($t) { Write-Host ""; Write-Host $t -ForegroundColor White }
function Ok($t) { Write-Host "  [ok] $t" -ForegroundColor Green }
function Warn($t) { Write-Host "  [!]  $t" -ForegroundColor Yellow }
function Ask($q) { $a = Read-Host "  $q [Y/n]"; return ($a -eq "" -or $a -match "^[Yy]") }
function Have($c) { return [bool](Get-Command $c -ErrorAction SilentlyContinue) }

Bold "1. Checking this PC"
$py = $null
foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
    if (Have $cand[0]) {
        $args_ = @($cand | Select-Object -Skip 1) + @("-c", "import sys; sys.exit(sys.version_info < (3, 11))")
        & $cand[0] @args_ 2>$null
        if ($LASTEXITCODE -eq 0) { $py = $cand; break }
    }
}
if (-not $py) {
    Warn "CLOVE needs Python 3.11 or newer."
    if ((Have "winget") -and (Ask "Install Python 3.12 with winget now?")) {
        winget install --exact --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
        Write-Host "  Python installed. Open a new PowerShell window and run install.ps1 again."
    } else {
        Write-Host "  Get it from https://www.python.org/downloads/windows/ (tick 'Add python.exe to PATH'), then run this again."
    }
    exit 1
}
$pyArgs = @($py | Select-Object -Skip 1)
Ok ("Python: " + (& $py[0] @pyArgs --version))
Ok ("This PC: " + (& $py[0] @pyArgs (Join-Path $app "plat.py") | ConvertFrom-Json).describe)

$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
            "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($chrome) { Ok "Chrome" } else { Warn "No Chrome: CLOVE can't control the web without it (winget install Google.Chrome)" }
if (Have "wt") { Ok "Windows Terminal" } else { Warn "No Windows Terminal: commands open in a plain console window (winget install Microsoft.WindowsTerminal)" }
$gitBash = @("$env:ProgramFiles\Git\bin\bash.exe", "$env:LOCALAPPDATA\Programs\Git\bin\bash.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($gitBash) { Ok "Git Bash (for coding agents)" }
else {
    Warn "No Git for Windows: CLOVE's coding agents (Claude Code and others) run their commands in Git Bash"
    if ((Have "winget") -and (Ask "Install Git for Windows with winget now?")) {
        winget install --exact --id Git.Git --accept-package-agreements --accept-source-agreements
    }
}

Bold "2. Setting up the assistant"
$venvPy = Join-Path $app ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { & $py[0] @pyArgs -m venv (Join-Path $app ".venv") }
& $venvPy -m pip install --quiet --upgrade pip
Write-Host "  Installing Python packages (a few minutes the first time)..."
& $venvPy -m pip install --quiet -r (Join-Path $app "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip could not install CLOVE's packages (see above)" }
if ((Have "nvidia-smi") -and ((nvidia-smi 2>$null) -ne $null)) {
    Write-Host "  NVIDIA GPU found: adding its CUDA libraries for Whisper (about 1.3 GB)..."
    & $venvPy -m pip install --quiet -r (Join-Path $app "requirements-gpu.txt")
}
Ok "Python packages installed"

$envFile = Join-Path $app ".env"
$friendEnv = Join-Path $app "friend.env"
if (-not (Test-Path $envFile) -and (Test-Path $friendEnv)) {
    # A friend build: its own setup asks for your name, your own keys, voice and how much control CLOVE gets.
    Copy-Item $friendEnv $envFile
    & $venvPy (Join-Path $app "friend_setup.py")
    if ($LASTEXITCODE) { Warn "Setup skipped: run  assistant\.venv\Scripts\python.exe assistant\friend_setup.py  later" }
    Ok "Settings saved: assistant\.env"
} elseif (-not (Test-Path $envFile)) {
    $lines = Get-Content (Join-Path $app ".env.example")
    $name = Read-Host "  Your first name (how CLOVE addresses you, Enter to skip)"
    $name = ($name -replace "[^A-Za-z -]", "")
    if ($name) { $lines = $lines -replace "^USER_NAME=.*", "USER_NAME=$name" }
    Write-Host "  CLOVE thinks with Google's Gemini. A free key: https://aistudio.google.com/apikey"
    $sec = Read-Host "  Paste your Gemini API key (hidden, Enter to skip and use the local brain only)" -AsSecureString
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    $key = ($key -replace "[^A-Za-z0-9_-]", "")
    if ($key) {
        if ($lines -match "^GEMINI_API_KEY=") { $lines = $lines -replace "^GEMINI_API_KEY=.*", "GEMINI_API_KEY=$key" }
        else { $lines += "GEMINI_API_KEY=$key" }
    }
    Set-Content -Path $envFile -Value $lines -Encoding UTF8
    if ($key) { Ok "Key saved to assistant\.env (inside your user folder)" }
    else { Warn "No key: add GEMINI_API_KEY to assistant\.env later, or install the local brain (step 6)" }
} else { Ok "Settings kept: assistant\.env" }

Bold "3. Start with Windows"
if (Ask "Start CLOVE automatically when you sign in?") {
    & (Join-Path $app "scripts\install_autostart.ps1")
}

Bold "4. Chrome extension (lets CLOVE use the web for you)"
if (Ask "Open Chrome's extension page now to add it (two clicks)?") {
    & (Join-Path $app "scripts\install_extension.ps1")
}

Bold "5. Clove Notch (the notch at the top of the screen, and the CLOVE app)"
$notchDir = Join-Path $env:LOCALAPPDATA "CLOVE\bin"
$bundled = Join-Path $here "bin\clove-notch.exe"            # in the Windows release zip and the installer
if (Test-Path $bundled) {
    New-Item -ItemType Directory -Force -Path $notchDir | Out-Null
    Copy-Item -Force (Join-Path $here "bin\clove-notch*.exe") $notchDir
    Ok "Clove Notch installed to $notchDir"
} elseif ((Have "cargo") -and (Have "npm")) {
    if (Ask "Build Clove Notch now (about 10 minutes the first time)?") {
        Push-Location (Join-Path $here "notch")
        npm install --no-audit --no-fund; npx tauri build --no-bundle
        Pop-Location
        New-Item -ItemType Directory -Force -Path $notchDir | Out-Null
        Copy-Item -Force (Join-Path $here "notch\target\release\clove-notch*.exe") $notchDir
        Ok "Installed to $notchDir"
    }
} else {
    Warn "Clove Notch comes ready-built in the Windows release; from source it needs Rust (cargo) and Node.js (npm)."
}
if ((Test-Path $notchDir) -and -not (($env:PATH -split ";") -contains $notchDir)) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not (($userPath -split ";") -contains $notchDir)) {
        [Environment]::SetEnvironmentVariable("Path", ($userPath.TrimEnd(";") + ";" + $notchDir), "User")
        Ok "Added $notchDir to your PATH (new windows see it)"
    }
}

Bold "6. Optional: the local brain (private, offline; best with an NVIDIA GPU with 8 GB)"
Write-Host "  Install Ollama (winget install Ollama.Ollama), then:  ollama pull qwen3:8b"

Bold "Checking everything"
Push-Location $app
& $venvPy agent.py --doctor
Pop-Location

Bold "Done"
Write-Host "  Start CLOVE:  assistant\run.cmd     (or the CLOVE shortcut in the Start menu)"
Write-Host '  Then say "Clove", and ask it something.'
