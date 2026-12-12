# CLOVE on other computers

CLOVE started on one machine: Arch Linux with Hyprland and an NVIDIA GPU. From 0.3.0 it also runs on Fedora,
Debian, Ubuntu, openSUSE and Windows. Everything that touched the desktop directly (typing, windows, the clipboard,
screenshots, volume, media keys, notifications, locking the screen, starting at login) now goes through
`assistant/plat.py`, which picks the right tool for the system it finds, and `assistant/win_desktop.py` on Windows.

Run `clove --doctor` (or `assistant/run.sh --doctor`, or `run.cmd --doctor` on Windows) to see what CLOVE found on
your computer and the one command that fills any gap.

## Supported systems

| System | Python | Status |
|---|---|---|
| Arch Linux, EndeavourOS, Manjaro, CachyOS | 3.12+ | Used daily (Hyprland). |
| Fedora 40 and newer | 3.12+ | Supported, checked in CI. Fedora 45 comes with Python 3.15, which CLOVE's on-device speech isn't built for yet: run `sudo dnf install python3.14` before installing to keep it, or CLOVE talks through Gemini only. |
| Debian 12 (bookworm) and newer | 3.11 | Supported, checked in CI. |
| Ubuntu 24.04, Mint 22, Pop!_OS 24.04 | 3.12 | Supported, checked in CI. |
| openSUSE Tumbleweed | 3.11+ | Supported, checked in CI. |
| Ubuntu 22.04, Debian 11 | 3.10 / 3.9 | Not supported: CLOVE needs Python 3.11. Install a newer Python (deadsnakes PPA) first. |
| Windows 10 and 11 (64-bit) | 3.11+ | Supported, checked in CI. |
| macOS | | Not supported yet. |

"Checked in CI" means `.github/workflows/test.yml` installs CLOVE's packages and runs the platform tests on that
system for every change. It doesn't have a microphone or a screen, so it can't prove voice and desktop control work
there; the checklist at the end is for that.

## What CLOVE uses on each desktop

| Job | Hyprland, Sway | GNOME (Wayland) | KDE (Wayland) | X11 (any) | Windows |
|---|---|---|---|---|---|
| Typing | wtype | ydotool | ydotool | xdotool | built in (SendInput) |
| Focused window | hyprctl / swaymsg | GNOME Shell | kdotool | xdotool | built in |
| Screenshots | grim | screenshot portal (python3-gi) | spectacle | maim or scrot | built in (Pillow) |
| Clipboard | wl-clipboard | wl-clipboard | wl-clipboard | xclip or xsel | built in |
| Volume | wpctl, pactl or amixer | same | same | same | pycaw |
| Media keys | MPRIS (gdbus or playerctl) | same | same | same | built in |
| Notifications | notify-send | same | same | same | Windows toast |
| Lock screen | loginctl | loginctl | loginctl | loginctl or xdg-screensaver | built in |
| Start at login | systemd user service, or ~/.config/autostart | same | same | same | Startup folder shortcut |

The installer asks your package manager for whatever is missing (`pacman`, `apt`, `dnf` or `zypper`) and shows the
command before it runs. On GNOME and KDE Wayland, typing needs the ydotool service: `systemctl --user enable --now ydotool`
(or `sudo systemctl enable --now ydotoold` on some distributions); the doctor says which.

## What works where

| Feature | Linux | Windows |
|---|---|---|
| Voice, wake word, Gemini and local Qwen brains | yes | yes |
| Opening apps, windows, typing, clipboard, screenshots | yes | yes |
| Chrome control (Clove Hands extension) | yes (Chrome or Chromium) | yes (Chrome) |
| Clove Notch | yes; tested on Hyprland. GNOME doesn't offer the layer-shell the notch uses, so there it shows as a normal window | yes |
| Coding agents (Claude Code, OpenCode) | yes | yes, with Git for Windows (the installer offers it) |
| Phone calls through the PC | yes, needs PipeWire | not yet: Windows has no equivalent of PipeWire's virtual devices without extra drivers |
| Lock when your phone leaves (Bluetooth) | yes, needs bluetoothctl | not yet |
| Local Whisper and Qwen on an NVIDIA GPU | yes | yes (CUDA libraries come from pip) |

## Installing

**Packages** (from a release): `.deb`, `.rpm` and Arch `.pkg.tar.zst` put CLOVE in `/opt/clove` and a `clove` command
in `/usr/bin`. Each person then runs `clove --setup` once; their Python packages go to `~/.local/share/clove/venv`,
their settings to `~/.config/clove/.env`, and nothing of theirs is in `/opt`. Remove with your package manager
(`sudo apt remove clove`, `sudo dnf remove clove`, `sudo pacman -R clove`), then `rm -rf ~/.local/share/clove`.

**Windows**: the setup `.exe` installs for you only, in `%LOCALAPPDATA%\Programs\CLOVE`, and needs no administrator
rights. Remove it in Settings > Apps.

**From the source**: `./install.sh` on Linux, `install.ps1` in PowerShell on Windows.

## Building the downloads

Push a version tag (`git tag v0.3.0 && git push origin v0.3.0`) and `.github/workflows/release.yml` builds every
package and the Windows installer, with `SHA256SUMS`, into a **draft** release. Nothing is public until you open the
draft on GitHub and press Publish.

To build by hand:
- Linux: `packaging/build-linux.sh 0.3.0` (needs [nfpm](https://nfpm.goreleaser.com); `SKIP_NOTCH=1` to skip the notch)
- Arch, natively: `cd packaging/arch && makepkg -si`
- Windows: `powershell -File packaging\build-windows.ps1 -Version 0.3.0` (needs Inno Setup 6)

## Testing on a real machine

CI can't hear or see, so before calling a system done, try this on it (about 15 minutes):

1. Install (package, setup `.exe` or installer script) and run `clove --doctor`. Every row should be green or say what to install.
2. Say "Clove, what can you do?" and hear an answer.
3. "Open the file manager", then "open Firefox" (or another installed app).
4. "Type hello world" with a text editor focused.
5. "What's on my screen?" (screenshot).
6. "Turn the volume down", "pause the music" while something plays (and that "pause" with nothing playing doesn't start it).
7. "Copy that" / "what's on my clipboard?".
8. "Open YouTube" (Chrome with the extension), then "search for lo-fi".
9. "Remind me in one minute to stretch" (a notification).
10. Log out and in: CLOVE starts by itself.
11. The notch shows at the top of the screen and reacts when CLOVE speaks.
12. Windows only: ask for a small coding task, which opens Windows Terminal with the agent.

Write down the system, desktop and anything that failed in an issue.
