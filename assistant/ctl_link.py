"""How a script reaches the running CLOVE's control socket (ctl.py), on Linux and on Windows. Standard library only:
clove-ctl, clove_mcp.py and the transcriber test use it from any Python.

Linux: a Unix socket, ~/.local/state/clove/ctl.sock, mode 600. Windows has no Unix sockets for asyncio, so CLOVE
listens on 127.0.0.1 at a random port and writes "port token" to ~/.local/state/clove/ctl.port (only the user can
read their profile); every command starts with that token, so another user's program on the same PC can't drive it.
"""
import os
import socket
import sys
from pathlib import Path

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "clove"
SOCK = STATE / "ctl.sock"
PORT_FILE = STATE / "ctl.port"
TCP = sys.platform == "win32"


def send(line: str, timeout: float = 15) -> str:
    """One command, one line back. Raises OSError when CLOVE isn't running."""
    line = line.replace("\n", " ")
    if TCP:
        try:
            port, token = PORT_FILE.read_text().split()
        except (OSError, ValueError) as e:
            raise ConnectionRefusedError("CLOVE isn't running (no control port)") from e
        s = socket.create_connection(("127.0.0.1", int(port)), timeout=timeout)
        line = f"{token} {line}"
    else:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(str(SOCK))
        except OSError:
            s.close()
            raise
    try:
        s.sendall((line + "\n").encode())
        data = b""
        while not data.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
        return data.decode(errors="replace").strip()
    finally:
        s.close()
