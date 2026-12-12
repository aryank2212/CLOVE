#!/usr/bin/env bash
# CLOVE installer. Run it from the CLOVE folder:  ./install.sh
# It sets up the assistant (a Python environment and your settings), then offers the login service, the Chrome
# extension and Clove Notch. Nothing needs root except installing missing system packages, which it only
# suggests. Safe to run again: it keeps your settings and skips what is already done.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
app="$here/assistant"
bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
ok() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }
ask() { local a; read -r -p "  $1 [Y/n] " a; [[ -z "$a" || "$a" =~ ^[Yy] ]]; }

case "$(uname -s)" in
  Linux) ;;
  MINGW*|MSYS*|CYGWIN*) echo "On Windows, run install.ps1 in PowerShell instead (see docs/PLATFORMS.md)."; exit 1;;
  *) echo "CLOVE runs on Linux and Windows."; exit 1;;
esac

bold "1. Checking this PC"
py=""
for c in python3.14 python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then py="$c"; break; fi
done
if [ -z "$py" ]; then
  echo "  CLOVE needs Python 3.11 or newer. Install it, then run ./install.sh again:"
  if command -v pacman >/dev/null; then echo "    sudo pacman -S python"
  elif command -v apt-get >/dev/null; then echo "    sudo apt install python3 python3-venv"
  elif command -v dnf >/dev/null; then echo "    sudo dnf install python3"
  elif command -v zypper >/dev/null; then echo "    sudo zypper install python3"; fi
  exit 1
fi
ok "Python: $("$py" --version)"
ok "This PC: $("$py" "$app/plat.py" | "$py" -c 'import json,sys; print(json.load(sys.stdin)["describe"])')"

# The system packages CLOVE uses here (audio, clipboard, typing, screenshots, notifications), from plat.py's list
# for this distribution and desktop. Only the ones this distribution has and that aren't installed yet are offered.
pm="$("$py" "$app/plat.py" --package-manager)"
want=( $("$py" "$app/plat.py" --packages) )
installed() {
  case "$pm" in
    pacman) pacman -Q "$1" >/dev/null 2>&1;;
    apt-get) dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "ok installed";;
    dnf|zypper) rpm -q --whatprovides "$1" >/dev/null 2>&1;;
    *) return 0;;
  esac
}
available() {
  case "$pm" in
    pacman) pacman -Si "$1" >/dev/null 2>&1;;
    apt-get) [ -n "$(apt-cache policy "$1" 2>/dev/null | grep -v '(none)' | grep 'Candidate:')" ];;
    dnf) dnf -q info "$1" >/dev/null 2>&1;;
    zypper) zypper --non-interactive --quiet info "$1" 2>/dev/null | grep -q "^Name";;
    *) return 1;;
  esac
}
missing=(); unknown=()
for p in "${want[@]}"; do
  installed "$p" && continue
  if available "$p"; then missing+=("$p"); else unknown+=("$p"); fi
done
if [ ${#missing[@]} -eq 0 ]; then
  ok "System packages: all there"
else
  warn "Missing system packages: ${missing[*]}"
  case "$pm" in
    pacman) cmd=(sudo pacman -S --needed "${missing[@]}");;
    apt-get) cmd=(sudo apt-get install -y "${missing[@]}");;
    dnf) cmd=(sudo dnf install -y "${missing[@]}");;
    zypper) cmd=(sudo zypper install -y "${missing[@]}");;
  esac
  if ask "Install them now with: ${cmd[*]} ?"; then
    "${cmd[@]}" && ok "System packages installed" || warn "That didn't work; CLOVE still runs, with those features off"
  else
    warn "Skipped. Later:  ${cmd[*]}"
  fi
fi
[ ${#unknown[@]} -gt 0 ] && warn "Not in this distribution's repositories (optional): ${unknown[*]}"
if command -v ydotool >/dev/null && [ "${XDG_SESSION_TYPE:-}" = wayland ] && ! ydotool debug >/dev/null 2>&1; then
  warn "Typing dictation on this desktop uses ydotool, whose service must run:  sudo systemctl enable --now ydotool"
fi
command -v google-chrome >/dev/null || command -v google-chrome-stable >/dev/null || command -v chromium >/dev/null \
  || command -v chromium-browser >/dev/null && ok "Chrome or Chromium" || warn "No Chrome or Chromium: CLOVE can't control the web without one"
"$py" -c 'import venv, ensurepip' 2>/dev/null || { echo "  Python's venv module is missing:  sudo apt install python3-venv"; exit 1; }

bold "2. Setting up the assistant"
if [ ! -x "$app/.venv/bin/python" ]; then
  "$py" -m venv "$app/.venv"
fi
"$app/.venv/bin/python" -m pip install --quiet --upgrade pip
echo "  Installing Python packages (a few minutes the first time)…"
"$app/.venv/bin/python" -m pip install --quiet -r "$app/requirements.txt"
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
  echo "  NVIDIA GPU found: adding its CUDA libraries for Whisper (about 1.3 GB)…"
  "$app/.venv/bin/python" -m pip install --quiet -r "$app/requirements-gpu.txt"
fi
ok "Python packages installed"

env="$app/.env"
if [ ! -f "$env" ] && [ -f "$app/friend.env" ]; then
  # A friend build: its own setup asks for your name, your own keys, voice and how much control CLOVE gets.
  cp "$app/friend.env" "$env"
  chmod 600 "$env"
  "$app/.venv/bin/python" "$app/friend_setup.py" || warn "Setup skipped: run  assistant/.venv/bin/python assistant/friend_setup.py  later"
  ok "Settings saved: assistant/.env"
elif [ ! -f "$env" ]; then
  cp "$app/.env.example" "$env"
  chmod 600 "$env"
  read -r -p "  Your first name (how CLOVE addresses you, Enter to skip): " name
  [ -n "$name" ] && sed -i "s/^USER_NAME=.*/USER_NAME=${name//[^A-Za-z -]/}/" "$env"
  echo "  CLOVE thinks with Google's Gemini. A free key: https://aistudio.google.com/apikey"
  read -r -s -p "  Paste your Gemini API key (hidden, Enter to skip and use the local brain only): " key; echo
  if [ -n "$key" ]; then
    if grep -q "^GEMINI_API_KEY=" "$env"; then sed -i "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=${key//[^A-Za-z0-9_-]/}|" "$env"
    else printf 'GEMINI_API_KEY=%s\n' "${key//[^A-Za-z0-9_-]/}" >> "$env"; fi
    ok "Key saved to assistant/.env (only you can read that file)"
  else
    warn "No key: add GEMINI_API_KEY to assistant/.env later, or install the local brain (step 6)"
  fi
else
  ok "Settings kept: assistant/.env"
fi

bold "3. Start with your session"
if ask "Start CLOVE automatically when you log in?"; then
  "$app/scripts/install_autostart.sh"
fi

bold "4. Chrome extension (lets CLOVE use the web for you)"
if ask "Open Chrome's extension page now to add it (two clicks)?"; then
  "$app/install_extension.sh" || warn "Could not open Chrome; run assistant/install_extension.sh later"
fi

bold "5. Clove Notch (the notch at the top of the screen, and the CLOVE app)"
if command -v cargo >/dev/null && command -v npm >/dev/null; then
  if ask "Build and install Clove Notch now (about 10 minutes the first time)?"; then
    echo "  (it needs WebKitGTK's development files: Arch webkit2gtk-4.1, Fedora webkit2gtk4.1-devel gtk3-devel"
    echo "   gtk-layer-shell-devel, Debian/Ubuntu libwebkit2gtk-4.1-dev libgtk-3-dev libgtk-layer-shell-dev)"
    (cd "$here/notch" && npm install --no-audit --no-fund && npx tauri build --no-bundle)
    mkdir -p "$HOME/.local/bin"
    install -m755 "$here/notch/target/release/clove-notch" "$HOME/.local/bin/clove-notch"
    install -m755 "$here/notch/target/release/clove-notch-hook" "$HOME/.local/bin/clove-notch-hook"
    ok "Installed to ~/.local/bin. Start it with:  clove-notch"
  fi
else
  warn "Building Clove Notch needs Rust (cargo) and Node.js (npm). Install them, then run ./install.sh again."
fi

bold "6. Optional: the local brain (private, offline; needs an NVIDIA GPU with 8 GB)"
echo "  Run later if you want it:  assistant/scripts/install_local.sh"

bold "Checking everything"
(cd "$app" && ./run.sh --doctor) || true

bold "Done"
if systemctl --user is-enabled clove.service >/dev/null 2>&1; then
  echo "  Start CLOVE now:  systemctl --user start clove     (from now on it starts when you log in)"
else
  echo "  Start CLOVE:  $app/run.sh"
fi
echo "  Then say \"Clove\", and ask it something."
