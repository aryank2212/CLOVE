"""CLOVE on other computers: Fedora, Debian/Ubuntu, Arch, openSUSE, on Hyprland, Sway, GNOME, KDE or X11, and
Windows. What each desktop is recognised as, which tools CLOVE would use there, the packages the installer asks
for, the control socket on both systems, and that every module imports on Windows."""
import asyncio
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import plat  # noqa: E402

fails = 0


def check(name, ok):
    global fails
    print(("PASS " if ok else "FAIL ") + name)
    fails += not ok


# ---- which desktop -------------------------------------------------------------------------------------------
check("Hyprland", plat.desktop({"XDG_CURRENT_DESKTOP": "Hyprland", "HYPRLAND_INSTANCE_SIGNATURE": "x"}) == "hyprland")
check("Sway", plat.desktop({"XDG_CURRENT_DESKTOP": "sway", "SWAYSOCK": "/run/x"}) == "sway")
check("GNOME (Ubuntu says ubuntu:GNOME)", plat.desktop({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}) == "gnome")
check("KDE Plasma", plat.desktop({"XDG_CURRENT_DESKTOP": "KDE"}) == "kde")
check("Xfce", plat.desktop({"XDG_CURRENT_DESKTOP": "XFCE"}) == "xfce")
check("Wayland session", plat.session({"XDG_SESSION_TYPE": "wayland"}) == "wayland")
check("X11 session", plat.session({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}) == "x11")
check("wlroots: Hyprland and Sway, not GNOME",
      plat.wlroots({"XDG_CURRENT_DESKTOP": "sway", "SWAYSOCK": "x"}) and not plat.wlroots({"XDG_CURRENT_DESKTOP": "GNOME"}))

# ---- which distribution --------------------------------------------------------------------------------------
for rel, fam in (({"ID": "fedora"}, "fedora"), ({"ID": "ubuntu", "ID_LIKE": "debian"}, "debian"),
                 ({"ID": "debian"}, "debian"), ({"ID": "linuxmint", "ID_LIKE": "ubuntu debian"}, "debian"),
                 ({"ID": "arch"}, "arch"), ({"ID": "endeavouros", "ID_LIKE": "arch"}, "arch"),
                 ({"ID": "nobara", "ID_LIKE": "rhel centos fedora"}, "fedora"),
                 ({"ID": "opensuse-tumbleweed", "ID_LIKE": "opensuse suse"}, "suse")):
    check(f"{rel['ID']} is {fam}", plat.distro_family(rel) == fam)

# ---- what the installer asks for -----------------------------------------------------------------------------
pk = plat.wanted_packages("fedora", "gnome", "wayland")
check("Fedora GNOME: portaudio, wl-clipboard, ydotool, no wtype", "portaudio" in pk and "wl-clipboard" in pk
      and "ydotool" in pk and "wtype" not in pk)
pk = plat.wanted_packages("debian", "kde", "x11")
check("Debian KDE on X11: libportaudio2, xclip, xdotool, spectacle", all(p in pk for p in
      ("libportaudio2", "xclip", "xdotool", "kde-spectacle")))
pk = plat.wanted_packages("arch", "hyprland", "wayland")
check("Arch Hyprland: wtype and grim, as today", "wtype" in pk and "grim" in pk and "portaudio" in pk)
check("every family lists its core packages", all(plat.wanted_packages(f, "gnome", "wayland")
                                                  for f in ("arch", "debian", "fedora", "suse")))
check("an unknown system asks for nothing", plat.wanted_packages("gentoo", "gnome", "wayland") == [])
check("install hint uses the right tool", plat.install_hint(["xclip"]).startswith("sudo ") if plat.IS_LINUX and plat.package_manager()
      else plat.install_hint(["xclip"]) == "")       # Windows: Linux package names mean nothing to winget

# ---- the folders and numbers it reads ------------------------------------------------------------------------
rt = plat.runtime_dir()
check("a private runtime folder", rt.is_dir())
total, avail = plat.memory()
check("memory is read", total > 0 and 0 <= avail <= total)
a, b = plat.cpu_times()
check("CPU time is read", a > 0 and b >= 0)
check("uptime is read", plat.uptime() > 0)
check("describe() names this system", len(plat.describe()) > 5)


# ---- the control socket (ctl.py, ctl_link.py) ----------------------------------------------------------------
async def ctl_roundtrip(tcp: bool, tmp: Path):
    import ctl
    import ctl_link
    old = (ctl.SOCK, ctl_link.SOCK, ctl_link.PORT_FILE, ctl_link.TCP)
    ctl.SOCK = ctl_link.SOCK = tmp / "ctl.sock"
    ctl_link.PORT_FILE = tmp / "ctl.port"
    ctl_link.TCP = tcp

    async def fake_command(a, line):
        return f"got {line}"
    real, ctl.command = ctl.command, fake_command
    server = asyncio.create_task(ctl.serve(None))
    for _ in range(50):                                    # until it listens
        await asyncio.sleep(0.05)
        if (ctl_link.PORT_FILE if tcp else ctl_link.SOCK).exists():
            break
    try:
        reply = await asyncio.to_thread(ctl_link.send, "status", 5)
        result = [reply == "got status"]
        if tcp:                                            # a program that doesn't know the token gets nothing
            import socket
            port = int(ctl_link.PORT_FILE.read_text().split()[0])

            def stranger():
                with socket.create_connection(("127.0.0.1", port), 5) as s:
                    s.sendall(b"0000 status\n")
                    return s.recv(100)
            result.append(await asyncio.to_thread(stranger) == b"")
        return all(result)
    finally:
        server.cancel()
        ctl.command = real
        ctl.SOCK, ctl_link.SOCK, ctl_link.PORT_FILE, ctl_link.TCP = old


import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    if hasattr(asyncio, "start_unix_server"):
        check("control socket: Unix socket (Linux)", asyncio.run(ctl_roundtrip(False, Path(d))))
    check("control socket: localhost + token (Windows)", asyncio.run(ctl_roundtrip(True, Path(d))))

# ---- every module imports on Windows -------------------------------------------------------------------------
if sys.platform != "win32":
    mods = sorted(p.stem for p in HERE.glob("*.py") if p.stem not in ("claude_view", "oc_view", "shell"))
    r = subprocess.run([sys.executable, str(HERE / "tests/winsim.py"), *mods], cwd=HERE, capture_output=True, text=True,
                       timeout=300, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    check(f"all {len(mods)} modules import as on Windows", r.returncode == 0)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-2000:])
else:
    import importlib
    bad = []
    for p in sorted(HERE.glob("*.py")):
        if p.stem in ("claude_view", "oc_view", "shell"):
            continue
        try:
            importlib.import_module(p.stem)
        except Exception as e:                            # noqa: BLE001
            bad.append(f"{p.stem}: {e}")
    check("every module imports on this Windows", not bad)
    print("\n".join(bad))

print("ALL PASSED" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
