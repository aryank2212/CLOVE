"""Pretend to be Windows, as far as an import can tell: sys.platform, no POSIX-only modules or functions,
a fake ctypes.windll and msvcrt. Usage: python tests/winsim.py module [module ...] (from the assistant folder).
It catches Linux-only code that runs at import time (fcntl, os.getuid, AF_UNIX at the top of a module); code inside
functions still needs a real Windows run (the CI's windows-latest job, or docs/PLATFORMS.md's checklist)."""
import builtins
import ctypes
import importlib
import os
import signal
import socket
import asyncio
import sys
import types
import traceback

sys.path.insert(0, os.getcwd())
# standard modules that look at sys.platform when imported: load them as the real (Linux) ones first
for _m in ("shutil", "subprocess", "pathlib", "tempfile", "platform", "uuid", "ctypes.util", "ctypes.wintypes",
           "http.server", "http.client", "urllib.request", "selectors", "multiprocessing", "webbrowser", "getpass",
           "logging.handlers", "sqlite3", "zoneinfo", "concurrent.futures", "email.utils", "ssl", "mimetypes",
           "asyncio.subprocess", "glob", "locale", "netrc", "smtplib", "imaplib", "wave", "zipfile", "tarfile",
           "hashlib", "hmac", "secrets", "random", "csv", "sched", "queue", "threading", "base64", "difflib",
           "shlex", "html.parser", "xml.etree.ElementTree", "statistics", "calendar", "datetime", "filecmp",
           "fnmatch", "pprint", "textwrap", "unicodedata", "string", "struct", "copy", "dataclasses", "enum",
           "functools", "itertools", "collections", "contextlib", "inspect", "typing", "traceback", "atexit",
           "signal", "socket", "json", "re", "math", "time", "io", "codecs", "importlib.util", "ipaddress",
           "urllib.parse", "http.cookiejar", "gzip", "bz2", "lzma", "operator", "heapq", "bisect", "array",
           "decimal", "fractions", "numbers", "abc", "weakref", "gc", "warnings", "argparse", "configparser",
           "plistlib", "colorsys", "binascii", "quopri", "email.message", "email.mime.text", "email.header",
           "mailbox", "ftplib", "telnetlib", "xmlrpc.client", "socketserver", "wsgiref.simple_server", "venv",
           "sysconfig", "site", "linecache", "tokenize", "ast", "dis", "pickle", "shelve", "dbm", "tomllib", "PIL.Image",
           "numpy", "sounddevice", "websockets", "websockets.asyncio.server", "websockets.asyncio.client",
           "google.genai", "google.genai.types", "dotenv", "ollama", "faster_whisper", "kokoro_onnx", "onnxruntime"):
    try:
        importlib.import_module(_m)
    except Exception:
        pass
sys.platform = "win32"
BLOCKED = {"fcntl", "pty", "termios", "resource", "pwd", "grp", "tty", "Xlib"}
_real_import = builtins.__import__


def _imp(name, *a, **k):
    if name.split(".")[0] in BLOCKED:
        raise ImportError(f"No module named '{name}' (Windows)")
    return _real_import(name, *a, **k)


builtins.__import__ = _imp
for f in ("getuid", "getgid", "geteuid", "getpgid", "killpg", "getloadavg", "setsid", "fork", "setpgrp", "sync"):
    if hasattr(os, f):
        delattr(os, f)
for s in ("SIGKILL", "SIGHUP", "SIGUSR1", "SIGUSR2", "SIGALRM", "SIGCHLD", "SIGQUIT", "SIGSTOP", "SIGCONT"):
    if hasattr(signal, s):
        delattr(signal, s)
for f in ("AF_UNIX",):
    if hasattr(socket, f):
        delattr(socket, f)
for f in ("start_unix_server", "open_unix_connection"):
    if hasattr(asyncio, f):
        delattr(asyncio, f)


class _Fn:
    def __init__(self, *a):
        self.argtypes = self.restype = None
    def __call__(self, *a, **k):
        return 0


class _Dll:
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        f = _Fn()
        setattr(self, n, f)
        return f


class _WinDll:
    def __getattr__(self, n):
        d = _Dll()
        setattr(self, n, d)
        return d


ctypes.windll = _WinDll()
ctypes.WinDLL = lambda *a, **k: _Dll()
ctypes.wintypes = importlib.import_module("ctypes.wintypes")
msv = types.ModuleType("msvcrt")
msv.locking = lambda *a: None
msv.LK_NBLCK, msv.LK_UNLCK = 2, 0
sys.modules["msvcrt"] = msv

bad = 0
for m in sys.argv[1:]:
    try:
        importlib.import_module(m)
    except SystemExit:
        pass
    except Exception:
        bad += 1
        print(f"--- {m}")
        traceback.print_exc(limit=-2)
print(f"{len(sys.argv) - 1 - bad} imported, {bad} failed")
sys.exit(1 if bad else 0)
