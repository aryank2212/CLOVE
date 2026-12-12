<div align="center">

<img src="notch/branding/clove-icon.svg" width="88" alt="The CLOVE mark">

# CLOVE

**A voice assistant for your Linux or Windows desktop that does the work itself, and asks before anything risky.**

![Status: early access](https://img.shields.io/badge/status-early%20access-fb923c)
![Linux](https://img.shields.io/badge/Linux-Arch%20%7C%20Fedora%20%7C%20Debian%20%7C%20Ubuntu-0e0f11)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0e0f11)
![Licence: AGPL-3.0 or commercial](https://img.shields.io/badge/licence-AGPL--3.0%20%7C%20commercial-34d399)

</div>

Say "Clove" and ask. CLOVE opens apps, runs commands, checks your machines, reads your screen, uses the web
in your own Chrome, types what you dictate, and hands real coding work to a coding agent. Whatever could break
something (installing, deleting, restarting, using sudo, sending or buying on a website) waits for your yes.

![The CLOVE window: a conversation, and a plan waiting for approval](docs/images/conversation.png)

<sub>Screenshots use demo data.</sub>

## What it does

- **Listens for its name.** Nothing goes to an AI until you say "Clove" (or turn the wake word off).
- **Answers out loud**, in a calm male or female voice, and shows the conversation in its window.
- **Does things on your PC**: opens apps and sites, changes volume, moves and closes windows, installs software
  with your package manager, runs commands, and tells you what happened.
- **Uses the web for you** in your own Chrome, with your logins: tabs, clicks, forms, WhatsApp Web.
- **Sees your screen** when you ask ("what's this error?"), and knows which project your terminal is in.
- **Looks after your machines**: health checks, logs and restarts on this PC and on servers you add over SSH.
- **Dictation**: speak, and it types into any app. Start a sentence with "Clove" to talk to it instead.
- **Clove Notch** (Orange): a soft orange glow at the top of the screen that speaks in sentences, and lights the
  whole screen edge when something is urgent (an approval that could break something, a call, CLOVE using your
  Chrome), with Allow / Deny for anything waiting.
- **Asks first.** A plan with steps appears for anything risky, and nothing happens until you approve it by
  voice, in the window, or on Clove Notch. This is enforced by the program, not left to the AI.

![Clove Notch at the top of the screen](docs/images/notch.png)

## What you need

| | |
|---|---|
| **Computer** | Linux with a graphical desktop (Arch, Fedora, Debian 12+, Ubuntu 24.04+, openSUSE; Hyprland, Sway, GNOME, KDE or X11) or Windows 10/11. Python 3.11 or newer. Day-to-day use is tested on Arch Linux (Omarchy) with Hyprland; see [Platforms](docs/PLATFORMS.md) for what works where. |
| **Microphone and speakers** | Any; a headset works best. |
| **An AI brain** | A free Google Gemini API key ([get one here](https://aistudio.google.com/apikey)), or an NVIDIA GPU with 8 GB for the fully local brain. |
| **Chrome or Chromium** | For anything on the web. |
| **To build Clove Notch** | Rust and Node.js (the installer tells you if they're missing). |

## Install

**From a release** (no building): download the file for your system from [Releases](https://github.com/aryank2212/CLOVE/releases).
- Debian, Ubuntu, Mint: `sudo apt install ./clove_*.deb`
- Fedora: `sudo dnf install ./clove-*.rpm` · openSUSE: `sudo zypper install ./clove-*.rpm`
- Arch: `sudo pacman -U clove-*.pkg.tar.zst`
- Then, as yourself: `clove --setup`
- Windows: run `CLOVE-…-windows-x64-setup.exe` (no administrator rights needed). It opens a window that asks the same questions as `install.sh`.

**From the source** (Linux; on Windows run `install.ps1` in PowerShell instead):

1. Download CLOVE:
   ```bash
   git clone https://github.com/aryank2212/CLOVE.git
   cd CLOVE
   ```
2. Run the installer and answer its questions (your name, your Gemini key, whether to start CLOVE at login):
   ```bash
   ./install.sh
   ```
3. Start it, or just log in again:
   ```bash
   systemctl --user start clove      # or, without systemd:  assistant/run.sh
   ```
4. Say **"Clove, what can you do?"**

The installer can be run again at any time; it keeps your settings.

## Everyday use

| To | Do |
|---|---|
| Talk to CLOVE | Say "Clove", then your request. |
| Stop it speaking | Press Esc, or click the mark. |
| Open the CLOVE window | The app grid (**CLOVE**), or Clove Notch. |
| Approve or reject a plan | Say yes or no, or press Approve / Reject in the window or on Clove Notch. |
| Dictate into any app | Say "start dictation"; "stop dictation" ends it. |
| Fold or unfold Clove Notch | Ctrl+Alt+N |
| Open the command palette | Ctrl+K in the window |

Every setting is in the window under **Preferences**, and in Clove Notch under **General** and **Shortcuts**.

## Privacy

- **What leaves your PC**: with the Gemini or Hybrid brain, what you say after the wake word (as audio or
  text) goes to Google's Gemini API under your own key, with the title of the focused window and, for a terminal,
  its folder and git branch. Screenshots are sent only when you ask CLOVE to look at the screen.
  With the Qwen brain, everything stays on this PC.
- **Before the wake word**: listening for "Clove" happens on this PC. Nothing is sent before you say it.
- **Keys and passwords** stay in `assistant/.env` on your PC, readable only by you, and are never shown in
  the window.
- **Logs and memory** are kept in `~/.local/state/clove/` on your PC. There is no telemetry and no account.

## Remove CLOVE

```bash
assistant/scripts/install_autostart.sh --remove      # stop it starting at login
rm -f ~/.local/bin/clove-notch ~/.local/bin/clove-notch-hook ~/.config/autostart/CLOVE.desktop
rm -rf ~/.local/state/clove ~/.config/clove-notch ~/.local/share/clove-notch   # settings, logs, memory
```
Then delete the CLOVE folder. In Chrome, remove the **Clove & Rose Hands** extension.

## Licence

CLOVE is dual-licensed:

- **[AGPL-3.0](LICENSE)**: free to use, change and share, as long as anything you distribute or run as a
  service is released under the same licence, with its source code.
- **Commercial licence**: for products and services that can't follow the AGPL. See [COMMERCIAL.md](COMMERCIAL.md).

Clove Notch (`notch/`) is a fork of [Coucou](https://github.com/Louis-CFM/coucou) by Louis Raillé and stays under
its [MIT licence](notch/LICENSE). Coucou's name, character, icon and sounds belong to its author and are not part
of CLOVE, which uses its own. Third-party notices: [NOTICE.md](NOTICE.md).

## More

- [The full guide](docs/GUIDE.md): every feature, the three brains, calls, routines, and the code map.
- [Design](docs/DESIGN.md): the colours, type and shapes shared by every part of CLOVE.
- [Clove Notch](notch/README.md): what it is and how to build it.
- [Security](SECURITY.md) · [Changes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

**Status**: early access, 0.3.0 "Orange". Used daily on one setup (Arch Linux with Hyprland and an NVIDIA GPU); other distributions and Windows are new, see [Platforms](docs/PLATFORMS.md). Please report
what doesn't work in [Issues](https://github.com/aryank2212/CLOVE/issues).
