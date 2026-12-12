"""CLOVE's desktop actions on Windows 10 and 11: the same tools as desktop.py, with Windows' own ways of doing them.

Built on what every Windows has (the Win32 API through ctypes, PowerShell, winget), so nothing extra is needed.
Two optional packages make it better and are installed by install.ps1: pycaw (reads and sets the exact volume; without
it, volume goes up and down in the 2% steps of the volume keys) and psutil (a terminal's folder, process lists).

Every function here is only ever called on Windows (desktop.py and plat.py check first), and none runs at import,
so this file can be imported, and tested, anywhere.
"""
from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
else:                                   # imported for tests on Linux: the names exist, nothing is called
    wintypes = None
    user32 = kernel32 = None

NO_WINDOW = 0x08000000


def _ps(script: str, timeout: float = 15, env: dict | None = None) -> subprocess.CompletedProcess | None:
    """Run PowerShell without a window. Values go in through environment variables, never into the script text."""
    try:
        return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                               "-Command", script], capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, **(env or {})}, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None


def _detach(argv):
    import plat
    plat.detach(argv)


# ---- Chrome ---------------------------------------------------------------------------------------------------
def chrome_exe() -> str:
    for name in ("chrome", "chrome.exe"):
        if shutil.which(name):
            return shutil.which(name)
    roots = [os.environ.get(v, "") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for root in filter(None, roots):
        for rel in (r"Google\Chrome\Application\chrome.exe", r"Chromium\Application\chrome.exe",
                    r"BraveSoftware\Brave-Browser\Application\brave.exe", r"Microsoft\Edge\Application\msedge.exe"):
            p = Path(root) / rel
            if p.exists():
                return str(p)
    try:                                     # what the installer registered
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as k:
                    return winreg.QueryValue(k, None)
            except OSError:
                continue
    except ImportError:
        pass
    return ""


# ---- clipboard (Win32: no window flashes, Unicode-safe) -------------------------------------------------------
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _clip_api():
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]


def _open_clipboard() -> bool:
    for _ in range(10):                      # another app may hold it for a moment
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.05)
    return False


def clipboard_get() -> str | None:
    _clip_api()
    if not _open_clipboard():
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ""
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def clipboard_set(text: str) -> bool:
    _clip_api()
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
    if not h:
        return False
    p = kernel32.GlobalLock(h)
    ctypes.memmove(p, data, size)
    kernel32.GlobalUnlock(h)
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        return bool(user32.SetClipboardData(CF_UNICODETEXT, h))   # the clipboard owns h from here on
    finally:
        user32.CloseClipboard()


# ---- notifications (a toast from PowerShell's own app id, which every Windows 10/11 can show) -----------------
TOAST = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$n = $t.GetElementsByTagName('text')
$n.Item(0).AppendChild($t.CreateTextNode($env:CLOVE_TITLE)) | Out-Null
$n.Item(1).AppendChild($t.CreateTextNode($env:CLOVE_BODY)) | Out-Null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($t))
"""


def notify(title: str, body: str = "") -> bool:
    r = _ps(TOAST, 10, {"CLOVE_TITLE": f"Clove: {title}"[:200], "CLOVE_BODY": body[:500]})
    return bool(r) and r.returncode == 0


# ---- keyboard: typing and the media/volume keys ---------------------------------------------------------------
INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 0x0002, 0x0004
VK = {"return": 0x0D, "tab": 0x09, "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
      "next": 0xB0, "previous": 0xB1, "stop": 0xB2, "play_pause": 0xB3, "alt": 0x12}

if sys.platform == "win32":
    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def _send(inputs) -> bool:
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
    return user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT)) == len(inputs)


def _key(vk: int, up: bool = False):
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(wVk=vk, wScan=0,
                                                                 dwFlags=KEYEVENTF_KEYUP if up else 0)))


def tap(vk: int, times: int = 1) -> bool:
    return all(_send([_key(vk), _key(vk, True)]) for _ in range(times))


def type_text(text: str) -> bool:
    """Type text into the focused window as Unicode key presses (any language, no clipboard)."""
    events = []
    for ch in text.replace("\r\n", "\n"):
        if ch == "\n":
            events += [_key(VK["return"]), _key(VK["return"], True)]
            continue
        for unit in _utf16_units(ch):
            events.append(INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(wVk=0, wScan=unit,
                                                                                 dwFlags=KEYEVENTF_UNICODE))))
            events.append(INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(
                wVk=0, wScan=unit, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))))
    for i in range(0, len(events), 200):                 # big batches can be dropped by slow apps
        if not _send(events[i:i + 200]):
            return False
        time.sleep(0.01)
    return True


def _utf16_units(ch: str) -> list[int]:
    b = ch.encode("utf-16-le")
    return [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]


def media(action: str) -> str:
    vk = {"play": "play_pause", "pause": "play_pause", "toggle": "play_pause", "next": "next",
          "previous": "previous"}.get(action)
    if not vk:
        return "error: action must be play, pause, toggle, next or previous"
    playing = _audio_playing()
    if (action == "pause" and playing is False) or (action == "play" and playing is True):
        return "nothing to pause" if action == "pause" else "already playing"   # the key would toggle the wrong way
    tap(VK[vk])
    return f"{action} sent to the media player"


def _audio_playing() -> bool | None:
    """True when some app is playing sound right now (pycaw audio sessions), None when pycaw isn't there.
    Windows has one play/pause key, so this keeps "pause" from starting playback."""
    try:
        from pycaw.pycaw import AudioUtilities
        return any(s.State == 1 and s.Process for s in AudioUtilities.GetAllSessions())   # 1 = active
    except Exception:
        return None


def _endpoint():
    """IAudioEndpointVolume of the default speakers through pycaw, or None."""
    try:
        from pycaw.pycaw import AudioUtilities
        dev = AudioUtilities.GetSpeakers()
        if hasattr(dev, "EndpointVolume"):           # pycaw 20240210+
            return dev.EndpointVolume
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return ctypes.cast(iface, ctypes.POINTER(IAudioEndpointVolume))
    except Exception:
        return None


def volume(action: str, percent: int = 0) -> str:
    if action not in ("up", "down", "set", "mute", "unmute", "get"):
        return "error: action must be up, down, set, mute, unmute or get"
    ep = _endpoint()
    if ep is not None:
        cur = ep.GetMasterVolumeLevelScalar()
        step = (percent or 10) / 100
        if action == "up":
            ep.SetMasterVolumeLevelScalar(min(1.0, cur + step), None)
        elif action == "down":
            ep.SetMasterVolumeLevelScalar(max(0.0, cur - step), None)
        elif action == "set":
            ep.SetMasterVolumeLevelScalar(max(0, min(100, percent)) / 100, None)
        elif action in ("mute", "unmute"):
            ep.SetMute(1 if action == "mute" else 0, None)
        level = round(ep.GetMasterVolumeLevelScalar() * 100)
        return f"volume {level}%{' (muted)' if ep.GetMute() else ''}"
    # No pycaw: the volume keys, 2% a press, as the keyboard's own keys would do it
    if action == "get":
        return "the exact volume needs pycaw (run install.ps1 again)"
    if action == "up":
        tap(VK["volume_up"], max(1, (percent or 10) // 2))
    elif action == "down":
        tap(VK["volume_down"], max(1, (percent or 10) // 2))
    elif action == "set":
        tap(VK["volume_down"], 50)
        tap(VK["volume_up"], max(0, min(100, percent)) // 2)
    else:
        tap(VK["volume_mute"])          # a toggle: without pycaw Windows doesn't say which state it is in
    return f"volume {action}" + (f" to {percent}%" if action == "set" else "")


# ---- windows --------------------------------------------------------------------------------------------------
SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE, WM_CLOSE = 3, 6, 9, 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


_API_READY = False


def _api():
    """Declare the Win32 signatures once: without them ctypes passes 64-bit window handles as 32-bit ints."""
    global _API_READY
    if _API_READY:
        return
    H, B, I, U = wintypes.HWND, wintypes.BOOL, ctypes.c_int, wintypes.UINT
    for fn, args, res in (("GetForegroundWindow", [], H), ("GetWindowTextLengthW", [H], I),
                          ("GetWindowTextW", [H, wintypes.LPWSTR, I], I),
                          ("GetWindowThreadProcessId", [H, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
                          ("IsIconic", [H], B), ("IsWindowVisible", [H], B), ("GetWindow", [H, U], H),
                          ("ShowWindow", [H, I], B), ("PostMessageW", [H, U, wintypes.WPARAM, wintypes.LPARAM], B),
                          ("SetForegroundWindow", [H], B), ("GetWindowRect", [H, ctypes.POINTER(wintypes.RECT)], B),
                          ("MoveWindow", [H, I, I, I, I, B], B), ("GetSystemMetrics", [I], I)):
        f = getattr(user32, fn)
        f.argtypes, f.restype = args, res
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, B, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _API_READY = True


def _exe_of(pid: int) -> str:
    _api()
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def _window_info(hwnd) -> dict:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = _exe_of(pid.value)
    return {"hwnd": hwnd, "title": buf.value, "pid": pid.value, "exe": exe,
            "app": Path(exe).stem if exe else "", "minimized": bool(user32.IsIconic(hwnd))}


def windows() -> list[dict]:
    """The visible, titled top-level windows, front to back."""
    _api()
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and not user32.GetWindow(hwnd, 4):
            found.append(_window_info(hwnd))       # GW_OWNER=4: skip dialogs owned by another window
        return True
    user32.EnumWindows(proto(each), 0)
    return [w for w in found if w["title"] not in ("Program Manager", "Windows Input Experience")]


def focused_window() -> dict:
    _api()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {}
    w = _window_info(hwnd)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    full = (rect.right - rect.left >= user32.GetSystemMetrics(0) and rect.bottom - rect.top >= user32.GetSystemMetrics(1))
    return {"app": w["app"], "title": w["title"], "pid": w["pid"], "fullscreen": bool(full)}


def _norm(s: str) -> str:
    return re.sub(r"[\s_.-]+", "", s.lower())


def _match(app: str) -> list[dict]:
    q = _norm(app)
    wins = windows()
    by_app = [w for w in wins if q and (q in _norm(w["app"]) or _norm(w["app"]) in WIN_ALIASES.get(app.lower().strip(), []))]
    return by_app or [w for w in wins if q and q in _norm(w["title"])]


def _focus(hwnd) -> bool:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    tap(VK["alt"])                       # Windows lets the app that last had input bring a window forward
    return bool(user32.SetForegroundWindow(hwnd))


def window(action: str, app: str = "", width: int = 0, height: int = 0, x: int = 0, y: int = 0) -> str:
    if action == "list":
        return "\n".join(f"{w['app']} | {w['title'][:70]}{' (minimized)' if w['minimized'] else ''}"
                         for w in windows())[:3000] or "no windows"
    _api()
    hits = _match(app)
    if not hits:
        return f"no window matching '{app}'"
    w = hits[0]
    h = w["hwnd"]
    if action == "close":
        user32.PostMessageW(h, WM_CLOSE, 0, 0)
    elif action == "focus":
        _focus(h)
    elif action == "maximize":
        user32.ShowWindow(h, SW_MAXIMIZE)
    elif action == "unmaximize":
        user32.ShowWindow(h, SW_RESTORE)
    elif action == "minimize":
        user32.ShowWindow(h, SW_MINIMIZE)
    elif action in ("resize", "move"):
        r = wintypes.RECT()
        user32.ShowWindow(h, SW_RESTORE)
        user32.GetWindowRect(h, ctypes.byref(r))
        nx, ny = (int(x), int(y)) if action == "move" else (r.left, r.top)
        nw, nh = (int(width), int(height)) if action == "resize" else (r.right - r.left, r.bottom - r.top)
        user32.MoveWindow(h, nx, ny, nw, nh, True)
    else:
        return f"unknown window action '{action}'"
    return f"{action} done on {w['app'] or w['title'][:40]}"


# ---- apps -----------------------------------------------------------------------------------------------------
# What people call an app, and what Windows calls it (a command, or a ms-settings:/shell: link).
APP_ALIASES = {
    "terminal": ["wt", "powershell"], "console": ["wt", "powershell"], "powershell": ["powershell"],
    "command prompt": ["cmd"], "cmd": ["cmd"],
    "files": ["explorer"], "file manager": ["explorer"], "explorer": ["explorer"], "file explorer": ["explorer"],
    "browser": ["chrome"], "chrome": ["chrome"], "google chrome": ["chrome"], "edge": ["msedge"],
    "settings": ["ms-settings:"], "control panel": ["control"], "text editor": ["notepad"], "editor": ["notepad"],
    "notepad": ["notepad"], "vs code": ["code"], "vscode": ["code"], "visual studio code": ["code"],
    "calculator": ["calc"], "task manager": ["taskmgr"], "system monitor": ["taskmgr"], "paint": ["mspaint"],
    "snipping tool": ["snippingtool"], "store": ["ms-windows-store:"], "microsoft store": ["ms-windows-store:"],
}
# The process a window belongs to, for apps whose program is named differently from what people say.
WIN_ALIASES = {"terminal": ["windowsterminal", "powershell", "cmd"], "files": ["explorer"],
               "chrome": ["chrome"], "browser": ["chrome", "msedge"], "vs code": ["code"], "vscode": ["code"],
               "calculator": ["calculatorapp", "calculator"], "settings": ["systemsettings"]}


def _start_menu_dirs() -> list[Path]:
    return [Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs"]


def _find_shortcut(name: str) -> Path | None:
    q = name.lower().strip()
    best = None
    for d in _start_menu_dirs():
        if not d.is_dir():
            continue
        for lnk in d.rglob("*.lnk"):
            stem = lnk.stem.lower()
            if "uninstall" in stem:
                continue
            if stem == q:
                return lnk
            if q in stem and (best is None or len(lnk.stem) < len(best.stem)):
                best = lnk
    return best


def _store_app(name: str) -> str:
    """The AppUserModelID of an installed Store app (Spotify, WhatsApp, Calculator...) whose name matches."""
    r = _ps("Get-StartApps | Where-Object { $_.Name -like ('*' + $env:CLOVE_APP + '*') } | "
            "Select-Object -First 1 -ExpandProperty AppID", 15, {"CLOVE_APP": name})
    return r.stdout.strip() if r and r.returncode == 0 else ""


def open_app(name: str) -> str:
    q = name.lower().strip()
    for cmd in APP_ALIASES.get(q, []):
        if cmd.endswith(":"):
            os.startfile(cmd)
            return f"opened {name}"
        if cmd == "chrome" and chrome_exe():
            _detach([chrome_exe()])
            return f"launched {name}"
        if shutil.which(cmd):
            _detach([shutil.which(cmd)])
            return f"launched {name} ({cmd})"
    if shutil.which(q.split()[0]) and " " not in q:
        _detach([shutil.which(q)])
        return f"launched {name}"
    lnk = _find_shortcut(name)
    if lnk:
        os.startfile(str(lnk))
        return f"launched {lnk.stem}"
    app_id = _store_app(name)
    if app_id:
        _detach(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
        return f"launched {name}"
    return f"no app found called '{name}'"


def end_processes(names: list[str], force: bool = False) -> bool:
    ended = False
    for n in names:
        exe = n if n.lower().endswith(".exe") else f"{n}.exe"
        try:
            r = subprocess.run(["taskkill", "/IM", exe, *(["/F"] if force else []), "/T"], capture_output=True,
                               text=True, timeout=10, creationflags=NO_WINDOW)
            ended = ended or r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass
    return ended


def quit_app(name: str, force: bool = False) -> str:
    q = name.lower().strip()
    if not q:
        return "error: which app?"
    if q in ("clove", "clove notch", "yourself", "you"):
        return "error: I won't quit myself; say 'go to sleep', or quit CLOVE from its tray icon"
    hits = [w for w in windows() if _norm(w["app"]) == _norm(q) or _norm(w["app"]) in WIN_ALIASES.get(q, [])
            or _norm(q) in _norm(w["app"])]
    if hits and not force:
        for w in hits:
            user32.PostMessageW(w["hwnd"], WM_CLOSE, 0, 0)
        return f"closed {len(hits)} window(s) of {name}"
    names = sorted({Path(w["exe"]).stem for w in hits if w["exe"]} or {q.replace(" ", "")})
    if end_processes(names, force):
        return f"{'force-quit' if force else 'quit'} {name}"
    return f"nothing called '{name}' is running"


# ---- commands and terminals -----------------------------------------------------------------------------------
def run_command(command: str, timeout: int = 30) -> str:
    """Run a PowerShell command as the user (the Windows counterpart of bash in run_command)."""
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                           capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           cwd=str(Path.home()), creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return f"timed out after {timeout}s (use delegate_to_claude for long jobs)"
    except OSError as e:
        return f"error: {e}"
    return f"exit {r.returncode}\n{(r.stdout + r.stderr).strip()[-2500:]}"


def run_in_terminal(command: str) -> str:
    """Open Windows Terminal (else a PowerShell window) running the command, and keep it open afterwards."""
    if shutil.which("wt"):
        _detach([shutil.which("wt"), "new-tab", "powershell.exe", "-NoExit", "-Command", command])
        return f"opened Windows Terminal running: {command}"
    subprocess.Popen(["powershell.exe", "-NoExit", "-Command", command], cwd=str(Path.home()),
                     creationflags=0x00000010)                    # CREATE_NEW_CONSOLE: a window he can see
    return f"opened PowerShell running: {command}"


def install_argv(packages: list[str], source: str) -> list[str]:
    """winget, the package manager that ships with Windows 10 (1809+) and 11. Packages are winget ids or names."""
    pk = [p for p in packages if re.fullmatch(r"[A-Za-z0-9._+-]+", p)]
    if not pk or len(pk) != len(packages):
        raise ValueError(f"invalid package names: {packages}")
    if not shutil.which("winget"):
        raise ValueError("winget isn't installed (get 'App Installer' from the Microsoft Store)")
    if len(pk) != 1:
        raise ValueError("winget installs one package at a time: make one install per package")
    return ["winget", "install", "--exact", "--id", pk[0], "--silent", "--disable-interactivity",
            "--accept-package-agreements", "--accept-source-agreements"]


# ---- who we are (for the Clove Notch pipe name) -----------------------------------------------------
_SID: str | None = None


def user_sid() -> str:
    """This account's SID, as `S-1-5-21-…`, the key Clove Notch puts in its pipe name (notch/src-tauri pipe.rs).
    Falls back to the user name, exactly as Clove Notch does when it can't read its own SID."""
    global _SID
    if _SID is None:
        line = _out(["whoami", "/user", "/fo", "csv", "/nh"])        # "domain\\user","S-1-5-21-…"
        sid = line.strip().rsplit(",", 1)[-1].strip('"') if line else ""
        _SID = sid if sid.startswith("S-") else os.environ.get("USERNAME", "user")
    return _SID


def _out(argv: list[str]) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=5,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


# ---- idle and lock (away.py, presence) ----------------------------------------------------------------
def idle_seconds() -> float:
    """Seconds since the last key press or mouse move (GetLastInputInfo)."""
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LII()
    li.cbSize = ctypes.sizeof(LII)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    ctypes.windll.kernel32.GetTickCount.restype = ctypes.c_uint
    return ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000


def screen_locked() -> bool:
    """The lock screen is up: LogonUI.exe runs only while Windows shows it (or the sign-in screen)."""
    return "LogonUI.exe" in _out(["tasklist", "/FI", "IMAGENAME eq LogonUI.exe", "/NH"])
