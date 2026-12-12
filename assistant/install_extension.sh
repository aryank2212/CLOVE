#!/usr/bin/env bash
# One-time: put the Clove Hands extension into Chrome (or Edge: ./install_extension.sh edge).
# Chrome never lets a program install an unpacked extension silently, so this opens the page and copies the folder path.
here="$(cd "$(dirname "$0")" && pwd)"
# The permanent folder (kept equal to this checkout's extension by CLOVE itself): Chrome keeps pointing at it when this
# checkout moves, is merged, or sits on a drive that is mounted late.
dir="${XDG_DATA_HOME:-$HOME/.local/share}/clove/chrome_extension"
mkdir -p "$dir" && cp -f "$here"/chrome_extension/{manifest.json,background.js,lib.js,popup.js,popup.html,wake.js} "$dir"/
if command -v wl-copy >/dev/null; then printf %s "$dir" | wl-copy; elif command -v xclip >/dev/null; then printf %s "$dir" | xclip -selection clipboard; elif command -v xsel >/dev/null; then printf %s "$dir" | xsel -ib; fi
if [ "${1:-}" = edge ]; then
  browser=$(command -v microsoft-edge microsoft-edge-stable | head -n1); page="edge://extensions"
else
  browser=$(command -v google-chrome google-chrome-stable chromium chromium-browser | head -n1); page="chrome://extensions"
fi
if [ -n "$browser" ]; then nohup "$browser" "$page" >/dev/null 2>&1 &
else echo "Chrome isn't installed, so open $page in your browser yourself."; fi
cat <<MSG
In the page that just opened:
  1. Turn on "Developer mode" (top right)
  2. Click "Load unpacked"
  3. (If Chrome says it is already installed from another folder, click Remove on the old Clove Hands first)
  4. Choose this folder (path is on your clipboard, or type it):  $dir
The extension icon then shows "ON" whenever Clove is running.
MSG
