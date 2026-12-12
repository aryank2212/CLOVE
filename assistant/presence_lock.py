"""Presence lock: Bluetooth disconnect -> lock screen, pause media, save state."""
import asyncio
import logging
import subprocess

log = logging.getLogger("clove.presence_lock")

def _connected_phones() -> int:
    out = subprocess.run(["bluetoothctl", "devices", "Connected"], capture_output=True, text=True, timeout=6).stdout
    return len([ln for ln in out.splitlines() if ln.strip()])

async def monitor(on_away, on_back, poll: float = 5.0):
    import shutil
    if not shutil.which("bluetoothctl"):
        log.info("presence lock off: it follows your phone over Bluetooth with bluetoothctl (BlueZ, Linux)")
        return
    was_away = False
    while True:
        try:
            away = _connected_phones() == 0
            if away and not was_away:
                was_away = True
                await on_away()
            elif not away and was_away:
                was_away = False
                await on_back()
        except Exception as e:
            log.warning("presence error: %s", e)
        await asyncio.sleep(poll)

def lock_screen() -> str:
    import plat
    return "screen locked" if plat.lock_screen() else "couldn't lock the screen on this desktop"

def pause_media() -> str:
    import desktop
    desktop.media("pause")
    return "media paused"
