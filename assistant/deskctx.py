"""What he is doing right now, without a screenshot: the focused window (Hyprland, Sway, KDE, X11, Windows, or
GNOME's Window Calls extension), and for a terminal or editor the folder it is in and its git branch. Instant and free, so
"fix this", "commit this" and "what's this error" know what "this" is before any vision call is needed."""
import subprocess
import time
from pathlib import Path

TERMINALS = {"alacritty", "kitty", "foot", "ghostty", "wezterm", "org.wezfurlong.wezterm", "com.mitchellh.ghostty",
             "gnome-terminal-server", "org.gnome.terminal", "org.gnome.ptyxis", "konsole", "xterm", "tilix", "windowsterminal", "powershell", "cmd", "pwsh",
             "xfce4-terminal", "mate-terminal", "terminator", "kgx", "org.gnome.console"}
_cache: tuple[float, dict] = (0.0, {})


def _run(*argv: str, timeout: float = 1.0) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _focused() -> dict:
    import plat
    return plat.focused_window()


def _deepest_cwd(pid: int) -> str:
    """A terminal's shell (or the program running in it) is a child of the terminal: follow the newest child."""
    import plat
    return plat.process_cwd(pid)


def _git(folder: str) -> str:
    if not folder or not Path(folder).is_dir():
        return ""
    branch = _run("git", "-C", folder, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not branch:
        return ""
    dirty = _run("git", "-C", folder, "status", "--porcelain").strip()
    n = len(dirty.splitlines()) if dirty else 0
    return f"git branch {branch}" + (f", {n} changed files" if n else ", clean")


def current(max_age: float = 1.5) -> dict:
    global _cache
    if time.monotonic() - _cache[0] < max_age:
        return _cache[1]
    w = _focused()
    if w.get("pid") and w.get("app", "").lower() in TERMINALS:
        w["folder"] = _deepest_cwd(int(w["pid"]))
    w.pop("pid", None)
    if w.get("folder"):
        w["git"] = _git(w["folder"])
    _cache = (time.monotonic(), w)
    return w


def note() -> str:
    """One line for the model, e.g. 'Focused window: kitty "nvim tools.py" in ~/clove (git branch main, clean)'."""
    w = current()
    if not w.get("app"):
        return ""
    s = f'Focused window: {w["app"]} "{w.get("title", "")[:90]}"'
    if w.get("folder"):
        s += f" in {w['folder'].replace(str(Path.home()), '~')}"
        if w.get("git"):
            s += f" ({w['git']})"
    return s


def busy_fullscreen() -> bool:
    """A fullscreen video or game: Clove should not interrupt with proactive remarks."""
    return bool(current().get("fullscreen"))
