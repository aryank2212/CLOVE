"""Where CLOVE is running, and the few desktop actions that differ between systems.

CLOVE was written on Arch Linux with Hyprland. This module is how the rest of it works the same on Fedora, Debian,
Ubuntu, openSUSE and Arch, on Hyprland, Sway, GNOME, KDE Plasma and X11 desktops, and on Windows 10/11. Each helper
tries what this PC has, best first, and says plainly what to install when nothing fits. Windows has its own
module (win_desktop.py); everything here that touches Windows goes through it.

Nothing here needs root, and nothing here installs anything.
"""
from __future__ import annotations

import functools
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"


# ---- running commands safely ----------------------------------------------------------------------------------
def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def run(argv: list[str], timeout: float = 5, input: str | None = None) -> subprocess.CompletedProcess | None:
    """subprocess.run that never raises for a missing program or a timeout (returns None instead)."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, input=input,
                              stdin=None if input is not None else subprocess.DEVNULL,
                              **({"creationflags": 0x08000000} if IS_WINDOWS else {}))   # CREATE_NO_WINDOW
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def out(argv: list[str], timeout: float = 5) -> str:
    r = run(argv, timeout)
    return r.stdout.strip() if r and r.returncode == 0 else ""


def ok(argv: list[str], timeout: float = 5, input: str | None = None) -> bool:
    r = run(argv, timeout, input)
    return bool(r) and r.returncode == 0


def detach(argv: list[str]):
    """Start a program that outlives CLOVE and never holds its terminal."""
    if IS_WINDOWS:
        flags = 0x00000008 | 0x00000200 | 0x08000000      # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    else:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


# ---- what this PC is ------------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def os_release() -> dict:
    if not IS_LINUX:
        return {}
    try:
        return platform.freedesktop_os_release()
    except OSError:
        return {}


FAMILIES = {"arch": ("arch", "manjaro", "endeavouros", "cachyos", "garuda", "omarchy", "artix"),
            "debian": ("debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin", "kali", "raspbian", "neon"),
            "fedora": ("fedora", "rhel", "centos", "rocky", "almalinux", "nobara", "ultramarine", "bazzite"),
            "suse": ("opensuse", "opensuse-tumbleweed", "opensuse-leap", "sles", "suse")}


def distro_family(rel: dict | None = None) -> str:
    """arch | debian | fedora | suse | windows | other: which package names and package manager apply."""
    if rel is None:
        if IS_WINDOWS:
            return "windows"
        rel = os_release()
    ids = [rel.get("ID", "").lower()] + rel.get("ID_LIKE", "").lower().split()
    for family, names in FAMILIES.items():
        if any(i in names or i.startswith(names) for i in ids if i):
            return family
    return "other"


def desktop(env: dict | None = None) -> str:
    """hyprland | sway | wlroots | gnome | kde | xfce | cinnamon | mate | x11 | windows | unknown."""
    if IS_WINDOWS and env is None:
        return "windows"
    e = os.environ if env is None else env
    if e.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if e.get("SWAYSOCK"):
        return "sway"
    names = e.get("XDG_CURRENT_DESKTOP", "").lower().split(":") + [e.get("DESKTOP_SESSION", "").lower()]
    for key, label in (("hyprland", "hyprland"), ("sway", "sway"), ("gnome", "gnome"), ("ubuntu", "gnome"),
                       ("kde", "kde"), ("plasma", "kde"), ("xfce", "xfce"), ("x-cinnamon", "cinnamon"),
                       ("cinnamon", "cinnamon"), ("mate", "mate"), ("niri", "wlroots"), ("river", "wlroots"),
                       ("wayfire", "wlroots"), ("labwc", "wlroots"), ("cosmic", "cosmic")):
        if any(key == n or n.startswith(key) for n in names if n):
            return label
    if session(e) == "x11":
        return "x11"
    return "unknown"


def session(env: dict | None = None) -> str:
    """wayland | x11 | windows | '' (no graphical session, e.g. over SSH)."""
    if IS_WINDOWS and env is None:
        return "windows"
    e = os.environ if env is None else env
    t = e.get("XDG_SESSION_TYPE", "").lower()
    if t in ("wayland", "x11"):
        return t
    if e.get("WAYLAND_DISPLAY"):
        return "wayland"
    if e.get("DISPLAY"):
        return "x11"
    return ""


def wlroots(env: dict | None = None) -> bool:
    """Compositors that take wlroots' protocols (virtual keyboard, screencopy): what wtype and grim need."""
    return desktop(env) in ("hyprland", "sway", "wlroots")


def describe() -> str:
    """One line for the brains and the doctor: 'Fedora Linux 41 (KDE Plasma), dnf, KDE on Wayland'."""
    if IS_WINDOWS:
        rel = platform.release()
        try:
            if int(platform.version().split(".")[-1]) >= 22000:   # Windows 11 still reports release "10"
                rel = "11"
        except ValueError:
            pass
        return f"Windows {rel}, apps with winget, Windows desktop"
    rel = os_release()
    name = rel.get("PRETTY_NAME") or rel.get("NAME") or platform.system()
    pm = package_manager()
    desk = {"kde": "KDE Plasma", "gnome": "GNOME", "hyprland": "Hyprland", "sway": "Sway"}.get(desktop(), desktop())
    s = session()
    return f"{name}{', packages with ' + pm if pm else ''}, {desk}{' on ' + s.title() if s else ''}"


# ---- folders --------------------------------------------------------------------------------------------------
def runtime_dir() -> Path:
    """Private per-login scratch: $XDG_RUNTIME_DIR on Linux, %LOCALAPPDATA%\\Temp\\clove on Windows."""
    if IS_WINDOWS:
        d = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Temp" / "clove"
        d.mkdir(parents=True, exist_ok=True)
        return d
    if os.environ.get("XDG_RUNTIME_DIR"):
        return Path(os.environ["XDG_RUNTIME_DIR"])
    d = Path(f"/run/user/{os.getuid()}")
    if d.is_dir():
        return d
    d = Path(f"/tmp/clove-{os.getuid()}")                     # no logind session (containers, some X11 setups)
    d.mkdir(mode=0o700, exist_ok=True)
    return d


def hostname() -> str:
    return platform.node() or os.environ.get("COMPUTERNAME", "") or "this-pc"


# ---- packages -------------------------------------------------------------------------------------------------
# This PC's own package manager, installing without questions (pkexec shows the desktop's password dialog).
PACKAGE_MANAGERS = {"pacman": ["pacman", "-S", "--needed", "--noconfirm"], "apt-get": ["apt-get", "install", "-y"],
                    "dnf": ["dnf", "install", "-y"], "zypper": ["zypper", "--non-interactive", "install"]}


def package_manager() -> str:
    if IS_WINDOWS:
        return "winget" if have("winget") else ""
    return next((pm for pm in PACKAGE_MANAGERS if have(pm)), "")


# ---- Chrome ---------------------------------------------------------------------------------------------------
def chrome_exe() -> str:
    """Google Chrome first (the Hands extension is published for it), then Chromium, then other Chromium browsers."""
    if IS_WINDOWS:
        from win_desktop import chrome_exe as win_chrome
        return win_chrome()
    for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser", "brave",
              "microsoft-edge", "microsoft-edge-stable", "vivaldi"):
        if have(c):
            return shutil.which(c)
    for flatpak in ("com.google.Chrome", "org.chromium.Chromium"):
        exports = [Path("/var/lib/flatpak/exports/bin") / flatpak, Path.home() / ".local/share/flatpak/exports/bin" / flatpak]
        for p in exports:
            if p.exists():
                return str(p)
    return ""


def chrome_user_dirs() -> list[Path]:
    """Every Chrome/Chromium user-data folder that exists here (for bookmarks), Chrome's first."""
    if IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        cands = [base / "Google/Chrome/User Data", base / "Chromium/User Data", base / "Microsoft/Edge/User Data",
                 base / "BraveSoftware/Brave-Browser/User Data"]
    else:
        cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        cands = [cfg / "google-chrome", cfg / "chromium", cfg / "BraveSoftware/Brave-Browser", cfg / "microsoft-edge",
                 Path.home() / ".var/app/com.google.Chrome/config/google-chrome",
                 Path.home() / ".var/app/org.chromium.Chromium/config/chromium"]
    return [p for p in cands if p.is_dir()]


# ---- open a file, folder or link ------------------------------------------------------------------------------
def open_default(target: str):
    if IS_WINDOWS:
        os.startfile(target)            # the Windows shell's own "open"
        return
    for opener in (["xdg-open"], ["gio", "open"], ["kde-open"], ["exo-open"]):
        if have(opener[0]):
            detach(opener + [target])
            return
    raise RuntimeError("no opener found (install xdg-utils)")


def launch_desktop_entry(app_id: str) -> bool:
    """Start an installed .desktop launcher by its id, with whichever tool this desktop has."""
    for argv in (["gtk-launch", app_id], ["gio", "launch", _desktop_file(app_id)], ["kioclient", "exec", _desktop_file(app_id)],
                 ["kioclient5", "exec", _desktop_file(app_id)], ["dex", _desktop_file(app_id)]):
        if have(argv[0]) and argv[-1]:
            detach(argv)
            return True
    return False


def desktop_entry_dirs() -> list[Path]:
    data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    dirs = [Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"]
    dirs += [Path(d) / "applications" for d in data.split(":") if d]
    dirs += [Path("/var/lib/flatpak/exports/share/applications"),
             Path.home() / ".local/share/flatpak/exports/share/applications",
             Path("/var/lib/snapd/desktop/applications")]
    seen, outl = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            outl.append(d)
    return outl


def _desktop_file(app_id: str) -> str:
    for d in desktop_entry_dirs():
        f = d / f"{app_id}.desktop"
        if f.exists():
            return str(f)
    return ""


# Apps people ask for by a generic name, per desktop: the first one installed wins.
GENERIC_APPS = {
    "files": ["nautilus", "dolphin", "nemo", "thunar", "caja", "pcmanfm-qt", "pcmanfm"],
    "settings": ["gnome-control-center", "systemsettings", "systemsettings5", "xfce4-settings-manager",
                 "cinnamon-settings", "mate-control-center"],
    "text editor": ["gnome-text-editor", "kate", "kwrite", "gedit", "mousepad", "xed", "pluma"],
    "calculator": ["gnome-calculator", "kcalc", "galculator", "mate-calc", "qalculate-gtk"],
    "system monitor": ["gnome-system-monitor", "plasma-systemmonitor", "ksysguard", "xfce4-taskmanager", "btop"],
}


# ---- clipboard ------------------------------------------------------------------------------------------------
def clipboard_get() -> str | None:
    """The clipboard's text, or None when there is no way to read it here."""
    if IS_WINDOWS:
        from win_desktop import clipboard_get as wg
        return wg()
    tries = []
    if session() == "wayland" and have("wl-paste"):
        tries.append(["wl-paste", "--no-newline", "--type", "text"])
    if have("xclip"):
        tries.append(["xclip", "-selection", "clipboard", "-o"])
    if have("xsel"):
        tries.append(["xsel", "--clipboard", "--output"])
    if have("wl-paste") and not tries:
        tries.append(["wl-paste", "--no-newline", "--type", "text"])
    for argv in tries:
        r = run(argv, 5)
        if r is not None and r.returncode == 0:
            return r.stdout
    if tries:
        return ""
    return None


def clipboard_set(text: str) -> bool:
    if IS_WINDOWS:
        from win_desktop import clipboard_set as ws
        return ws(text)
    tries = []
    if session() == "wayland" and have("wl-copy"):
        tries.append(["wl-copy"])
    if have("xclip"):
        tries.append(["xclip", "-selection", "clipboard"])
    if have("xsel"):
        tries.append(["xsel", "--clipboard", "--input"])
    if have("wl-copy") and ["wl-copy"] not in tries:
        tries.append(["wl-copy"])
    for argv in tries:
        try:      # wl-copy and xclip stay running to serve the clipboard: don't wait for them to exit
            p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            p.communicate(text.encode(), timeout=3)
            if p.returncode in (0, None):
                return True
        except subprocess.TimeoutExpired:
            return True                  # still serving the selection: that is success for xclip
        except OSError:
            continue
    return False


def clipboard_hint() -> str:
    if IS_WINDOWS:
        return ""
    return "install wl-clipboard (Wayland) or xclip (X11)"


# ---- notifications --------------------------------------------------------------------------------------------
def notify(title: str, body: str = "", urgent: bool = False, icon: str = "audio-input-microphone") -> bool:
    if IS_WINDOWS:
        from win_desktop import notify as wn
        return wn(title, body)
    if have("notify-send"):
        return ok(["notify-send", "-a", "Clove", "-i", icon, *(["-u", "critical"] if urgent else []), title, body])
    if have("gdbus"):           # the freedesktop notification service, which every desktop runs
        return ok(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
                   "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify", "Clove", "0",
                   icon, title, body, "[]", "{}", "5000"])
    return False


# ---- typing into the focused window (dictation) ---------------------------------------------------------------
def type_text(text: str) -> str:
    """Type into whatever window has focus. 'typed', 'copied' (it went to the clipboard, paste with Ctrl+V) or an
    error saying what to install. wtype needs a wlroots compositor; ydotool works on any Wayland (its daemon must
    run); xdotool on X11 and XWayland."""
    if IS_WINDOWS:
        from win_desktop import type_text as wt
        return "typed" if wt(text) else "error: Windows refused the typing (is an admin window focused?)"
    tries = []
    if session() == "wayland":
        if wlroots() and have("wtype"):
            tries.append(["wtype", "-"])
        if have("ydotool"):
            tries.append(["ydotool", "type", "--file", "-"])
        if have("wtype") and ["wtype", "-"] not in tries:
            tries.append(["wtype", "-"])                  # some non-wlroots compositors take it too (KWin 6.1+)
    if have("xdotool") and (session() == "x11" or os.environ.get("DISPLAY")):
        tries.append(["xdotool", "type", "--clearmodifiers", "--file", "-"])
    for argv in tries:
        if ok(argv, 20, input=text):
            return "typed"
    if clipboard_set(text):
        notify("Clove dictation", "Copied: press Ctrl+V to paste")
        return "copied"
    want = "wtype" if wlroots() else ("ydotool" if session() == "wayland" else "xdotool")
    return f"error: nothing can type here: install {want}, or {clipboard_hint()} for copy and paste"


# ---- the focused window ---------------------------------------------------------------------------------------
def focused_window() -> dict:
    """{app, title, pid, fullscreen} of the window with focus, or {} when this desktop doesn't say."""
    if IS_WINDOWS:
        from win_desktop import focused_window as wf
        return wf()
    d = desktop()
    if d == "hyprland" and have("hyprctl"):
        try:
            w = json.loads(out(["hyprctl", "activewindow", "-j"], 1.0) or "{}")
            return {"app": w.get("class", ""), "title": w.get("title", ""), "pid": w.get("pid") or 0,
                    "fullscreen": bool(w.get("fullscreen"))}
        except ValueError:
            return {}
    if d == "sway" and have("swaymsg"):
        try:
            tree = json.loads(out(["swaymsg", "-t", "get_tree"], 1.0) or "{}")
        except ValueError:
            return {}
        f = _sway_find(tree, lambda n: n.get("focused"))
        if f:
            return {"app": f.get("app_id") or (f.get("window_properties") or {}).get("class", ""),
                    "title": f.get("name") or "", "pid": f.get("pid") or 0, "fullscreen": bool(f.get("fullscreen_mode"))}
        return {}
    if d == "gnome":
        w = _gnome_windows_focused()
        if w:
            return w
    if d == "kde" and have("kdotool"):
        wid = out(["kdotool", "getactivewindow"], 1.0)
        if wid:
            return {"app": out(["kdotool", "getwindowclassname", wid], 1.0),
                    "title": out(["kdotool", "getwindowname", wid], 1.0),
                    "pid": int(out(["kdotool", "getwindowpid", wid], 1.0) or 0), "fullscreen": False}
    if os.environ.get("DISPLAY") and have("xdotool"):       # X11, or an XWayland window on Wayland
        wid = out(["xdotool", "getactivewindow"], 1.0)
        if wid:
            cls = out(["xdotool", "getwindowclassname", wid], 1.0) if have("xdotool") else ""
            return {"app": cls, "title": out(["xdotool", "getwindowname", wid], 1.0),
                    "pid": int(out(["xdotool", "getwindowpid", wid], 1.0) or 0), "fullscreen": False}
    return {}


def _sway_find(node: dict, pred):
    if pred(node):
        return node
    for c in node.get("nodes", []) + node.get("floating_nodes", []):
        hit = _sway_find(c, pred)
        if hit:
            return hit
    return None


def _gnome_windows_focused() -> dict:
    raw = out(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path",
               "/org/gnome/Shell/Extensions/Windows", "--method", "org.gnome.Shell.Extensions.Windows.List"], 1.0)
    try:
        wins = json.loads(raw[raw.index("["):raw.rindex("]") + 1].replace("\\'", "'")) if "[" in raw else []
    except ValueError:
        return {}
    w = next((x for x in wins if x.get("focus")), {})
    return {"app": w.get("wm_class", ""), "title": w.get("title", ""), "pid": w.get("pid") or 0,
            "fullscreen": False} if w else {}


# ---- processes ------------------------------------------------------------------------------------------------
def process_cwd(pid: int) -> str:
    """A terminal's folder: the newest child of its process (the shell, or what runs in it), and that one's cwd."""
    if not pid:
        return ""
    if IS_LINUX:
        for _ in range(4):
            try:
                kids = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
            except OSError:
                break
            if not kids:
                break
            pid = int(kids[-1])
        try:
            return os.readlink(f"/proc/{pid}/cwd")
        except OSError:
            return ""
    try:                                               # Windows (and anything else): psutil when it is installed
        import psutil
        p = psutil.Process(pid)
        for _ in range(4):
            kids = p.children()
            if not kids:
                break
            p = max(kids, key=lambda k: k.create_time())
        return p.cwd()
    except Exception:
        return ""


def end_processes(names: list[str], force: bool = False) -> bool:
    """End this user's processes whose program name starts with any of `names`. True if any ended."""
    if IS_WINDOWS:
        from win_desktop import end_processes as we
        return we(names, force)
    sig = "-KILL" if force else "-TERM"
    ended = False
    for n in names:
        ended = ok(["pkill", sig, "-i", "-u", str(os.getuid()), f"^{re.escape(n)}"]) or ended
    return ended


def kill_tree(pid: int, force: bool = False) -> bool:
    """End a process and everything it started. On Linux the process must have been started with
    start_new_session=True (its own process group); on Windows taskkill /T walks the tree."""
    if IS_WINDOWS:
        return ok(["taskkill", "/PID", str(pid), "/T"] + (["/F"] if force else []), 10)
    import signal
    try:
        os.killpg(pid, signal.SIGKILL if force else signal.SIGTERM)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
            return True
        except OSError:
            return False


def pid_alive(pid: int) -> bool:
    if IS_WINDOWS:
        return str(pid) in out(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"])
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def bash() -> str:
    """bash for the scripts CLOVE runs (coding agents, machine checks). On Windows that is Git for Windows' bash:
    System32's bash.exe is WSL's, which runs in another file system, so it is never picked."""
    if not IS_WINDOWS:
        return "bash"
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "") + r"\Programs"):
        p = Path(base) / "Git" / "bin" / "bash.exe"
        if p.is_file():
            return str(p)
    found = shutil.which("bash") or ""
    return found if found and "system32" not in found.lower() else "bash"


# ---- system numbers (dashboard, health) -----------------------------------------------------------------------
# /proc on Linux; psutil when it is installed (it is on Windows, from requirements.txt); a few Win32 calls when not.
def _psutil():
    try:
        import psutil
        return psutil
    except ImportError:
        return None


def cpu_times() -> tuple[float, float]:
    """(total, idle) CPU time since boot, in any unit; the difference of two samples gives the load."""
    if IS_LINUX:
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        return float(sum(v)), float(v[3] + (v[4] if len(v) > 4 else 0))
    ps = _psutil()
    if ps:
        t = ps.cpu_times()
        return float(sum(t)), float(t.idle)
    if IS_WINDOWS:
        import ctypes
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        return float(kernel.value + user.value), float(idle.value)     # kernel time includes idle time
    return 0.0, 0.0


def memory() -> tuple[int, int]:
    """(total, available) bytes of RAM."""
    if IS_LINUX:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0]) * 1024
        return info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0))
    ps = _psutil()
    if ps:
        m = ps.virtual_memory()
        return m.total, m.available
    if IS_WINDOWS:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                        ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
        m = MS()
        m.len = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return int(m.total), int(m.avail)
    return 0, 0


def net_bytes() -> tuple[int, int]:
    """(received, sent) bytes on real network interfaces (no loopback, docker or bridges)."""
    skip = ("lo", "docker", "veth", "br-", "virbr", "Loopback")
    if IS_LINUX:
        rx = tx = 0
        with open("/proc/net/dev") as f:
            for line in f.readlines()[2:]:
                name, data = line.split(":", 1)
                if name.strip().startswith(skip):
                    continue
                d = data.split()
                rx, tx = rx + int(d[0]), tx + int(d[8])
        return rx, tx
    ps = _psutil()
    if ps:
        c = {k: v for k, v in ps.net_io_counters(pernic=True).items() if not k.startswith(skip)}
        return sum(v.bytes_recv for v in c.values()), sum(v.bytes_sent for v in c.values())
    return 0, 0


def uptime() -> float:
    if IS_LINUX:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    if IS_WINDOWS:
        import ctypes
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return ctypes.windll.kernel32.GetTickCount64() / 1000
    ps = _psutil()
    import time
    return time.time() - ps.boot_time() if ps else 0.0


def loadavg() -> list[float]:
    try:
        return [round(x, 2) for x in os.getloadavg()]
    except (AttributeError, OSError):              # Windows has no load average
        return []


# ---- screen lock, idle ----------------------------------------------------------------------------------------
def lock_screen() -> bool:
    if IS_WINDOWS:
        import ctypes
        return bool(ctypes.windll.user32.LockWorkStation())
    for argv in (["loginctl", "lock-session"], ["xdg-screensaver", "lock"], ["gnome-screensaver-command", "-l"],
                 ["dm-tool", "lock"]):
        if have(argv[0]) and ok(argv):
            return True
    return False


def screen_locked() -> bool | None:
    """True or False when this desktop says whether the screen is locked, None when it can't tell."""
    if IS_WINDOWS:
        from win_desktop import screen_locked as wl
        return wl()
    if have("loginctl"):
        v = out(["loginctl", "show-session", "auto", "-p", "LockedHint", "--value"], 4)
        if v in ("yes", "no"):
            return v == "yes"
    if desktop() == "gnome":
        r = out(["gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver", "--object-path",
                 "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.GetActive"], 3)
        if r:
            return "true" in r
    return None


def activity_mark() -> str:
    """A string that changes whenever he uses the computer (pointer, focused window, input idle time)."""
    if IS_WINDOWS:
        from win_desktop import idle_seconds
        import time
        return f"{int(time.time() - idle_seconds())}|{focused_window().get('title', '')}"   # last input, to the second
    if desktop() == "hyprland" and have("hyprctl"):
        pos = out(["hyprctl", "cursorpos"], 2)
        w = focused_window()
        return f"{pos}|{w.get('pid', '')}|{w.get('title', '')}"
    w = focused_window()
    return f"{w.get('pid', '')}|{w.get('title', '')}" if w else ""


# ---- screenshots ----------------------------------------------------------------------------------------------
def screenshot_png(dest: Path, portal_helper: Path | None = None, timeout: int = 20) -> Path:
    """Take a full screenshot into `dest` (PNG) with the best tool for this desktop. Raises with a fix hint.
    grim on wlroots; the desktop portal on GNOME, KDE and other Wayland desktops; spectacle on KDE as a second
    try; Pillow's ImageGrab on X11 and Windows."""
    dest = Path(dest)
    errors = []
    if IS_WINDOWS or (session() == "x11"):
        try:
            from PIL import ImageGrab
            ImageGrab.grab(all_screens=True).save(dest, "PNG")
            return dest
        except Exception as e:                      # X11 without an XLib Pillow build: try the tools below
            errors.append(f"ImageGrab: {e}")
            if IS_WINDOWS:
                raise RuntimeError("; ".join(errors))
    if wlroots() and have("grim"):
        if ok(["grim", str(dest)], timeout):
            return dest
        errors.append("grim failed")
    if portal_helper and portal_helper.exists():
        py = _system_python_with_gi()
        if py:
            r = run([py, str(portal_helper), str(timeout)], timeout + 20)
            if r and r.returncode == 0 and r.stdout.strip():
                src = Path(r.stdout.strip())
                try:
                    shutil.move(str(src), dest)
                    return dest
                except OSError as e:
                    errors.append(f"portal file: {e}")
            else:
                errors.append("portal: " + ((r.stderr.strip()[:160] if r else "") or "no answer"))
        else:
            errors.append("portal: no system Python with GObject bindings (python3-gi / python-gobject)")
    if desktop() == "kde" and have("spectacle"):
        if ok(["spectacle", "-b", "-n", "-f", "-o", str(dest)], timeout) and dest.exists():
            return dest
        errors.append("spectacle failed")
    if session() == "x11" or os.environ.get("DISPLAY"):
        for argv in (["maim", str(dest)], ["scrot", "-o", str(dest)], ["import", "-window", "root", str(dest)]):
            if have(argv[0]) and ok(argv, timeout) and dest.exists():
                return dest
    hint = "install grim" if wlroots() else ("python3-gi for the screenshot portal" if session() == "wayland"
                                              else "install maim or scrot")
    raise RuntimeError(f"screenshot failed ({'; '.join(errors) or 'no tool'}); {hint}")


@functools.lru_cache(maxsize=1)
def _system_python_with_gi() -> str:
    """The portal helper needs GLib's Python bindings, which distributions ship for their own Python only."""
    for py in ("/usr/bin/python3", shutil.which("python3") or "", sys.executable):
        if py and Path(py).exists() and ok([py, "-c", "import gi"], 5):
            return py
    return ""


# ---- startup at login -----------------------------------------------------------------------------------------
def has_systemd_user() -> bool:
    """A systemd user manager is running for this login (true on Arch, Fedora, Debian and Ubuntu desktops)."""
    if not (IS_LINUX and have("systemctl")):
        return False
    return Path(f"/run/user/{os.getuid()}/systemd").exists() or ok(["systemctl", "--user", "show-environment"], 3)


def start_user_service(name: str) -> bool:
    """`systemctl --user start NAME`, False when there is no user systemd (Windows, containers, some setups)."""
    return IS_LINUX and have("systemctl") and ok(["systemctl", "--user", "start", name], 10)


def stop_user_service(name: str) -> bool:
    return IS_LINUX and have("systemctl") and ok(["systemctl", "--user", "stop", name], 10)


# ---- what is missing, for the doctor and the installer --------------------------------------------------------
# The tools each feature uses here, per family, as package names. One list, read by doctor.py and install.sh's
# helper (packaging/linux/deps.py prints it), so the installer and the doctor never disagree.
SYSTEM_PACKAGES = {
    "arch": {"core": ["python", "portaudio", "libnotify", "xdg-utils", "python-gobject", "libpulse"],
             "wayland": ["wl-clipboard", "wtype", "grim", "ydotool"], "x11": ["xclip", "xdotool", "maim"],
             "kde": ["kdotool", "spectacle"], "notch": ["webkit2gtk-4.1", "gtk3", "gtk-layer-shell"]},
    "debian": {"core": ["python3", "python3-venv", "python3-pip", "libportaudio2", "libnotify-bin", "xdg-utils",
                        "python3-gi", "pulseaudio-utils"],
               "wayland": ["wl-clipboard", "wtype", "grim", "ydotool"], "x11": ["xclip", "xdotool", "maim"],
               "kde": ["kde-spectacle"], "notch": ["libwebkit2gtk-4.1-0", "libgtk-3-0", "libgtk-layer-shell0"]},
    "fedora": {"core": ["python3", "python3-pip", "portaudio", "libnotify", "xdg-utils", "python3-gobject",
                        "pulseaudio-utils"],
               "wayland": ["wl-clipboard", "wtype", "grim", "ydotool"], "x11": ["xclip", "xdotool", "maim"],
               "kde": ["spectacle"], "notch": ["webkit2gtk4.1", "gtk3", "gtk-layer-shell"]},
    "suse": {"core": ["python3", "portaudio", "libnotify-tools", "xdg-utils", "python3-gobject", "pulseaudio-utils"],
             "wayland": ["wl-clipboard", "wtype", "grim", "ydotool"], "x11": ["xclip", "xdotool", "maim"],
             "kde": ["spectacle"], "notch": ["libwebkit2gtk-4_1-0", "gtk3", "gtk-layer-shell"]},
}


# The program each package gives, to tell what is already there (doctor.py) without asking the package manager.
PROVIDES = {"wl-clipboard": "wl-copy", "wtype": "wtype", "grim": "grim", "ydotool": "ydotool", "xclip": "xclip",
            "xdotool": "xdotool", "maim": "maim", "kdotool": "kdotool", "spectacle": "spectacle",
            "kde-spectacle": "spectacle", "libnotify": "notify-send", "libnotify-bin": "notify-send",
            "libnotify-tools": "notify-send", "xdg-utils": "xdg-open", "libpulse": "pactl",
            "pulseaudio-utils": "pactl"}


def missing_tools() -> list[str]:
    """Packages from wanted_packages() whose program isn't on PATH (libraries aren't checked)."""
    return [p for p in wanted_packages() if p in PROVIDES and not have(PROVIDES[p])]


def install_hint(pkgs: list[str]) -> str:
    pm = package_manager()
    if not pkgs or not pm or IS_WINDOWS:
        return ""
    cmd = {"pacman": "pacman -S --needed", "apt-get": "apt install", "dnf": "dnf install", "zypper": "zypper install"}[pm]
    return f"sudo {cmd} {' '.join(pkgs)}"


def wanted_packages(family: str | None = None, desk: str | None = None, sess: str | None = None) -> list[str]:
    fam = SYSTEM_PACKAGES.get(family or distro_family(), {})
    if not fam:
        return []
    d, s = desk or desktop(), sess or session()
    pkgs = list(fam["core"])
    if s == "wayland":
        pkgs += [p for p in fam["wayland"] if p != "wtype" or d in ("hyprland", "sway", "wlroots", "kde")]
    if s == "x11":
        pkgs += fam["x11"]
    elif s == "wayland" and d in ("gnome", "kde"):
        pkgs += ["xclip", "xdotool"]                  # for XWayland apps, where Wayland gives CLOVE no way in
    if d == "kde":
        pkgs += fam["kde"]
    seen = []
    for p in pkgs:
        if p not in seen:
            seen.append(p)
    return seen


if __name__ == "__main__":          # python plat.py: what CLOVE sees here (used by the installer and bug reports)
    if sys.argv[1:] == ["--packages"]:             # install.sh: the system packages this computer wants, one line
        print(" ".join(wanted_packages()))
        sys.exit(0)
    if sys.argv[1:] == ["--package-manager"]:
        print(package_manager())
        sys.exit(0)
    print(json.dumps({"describe": describe(), "family": distro_family(), "desktop": desktop(), "session": session(),
                      "package_manager": package_manager(), "chrome": chrome_exe(),
                      "packages": wanted_packages()}, indent=2))
