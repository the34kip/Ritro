#!/usr/bin/env python3
"""Ritro Launcher v1.0.22 source patch loader (idempotent). Run from the repo root.

The patch itself is kept compressed in scripts/launcher_v122.b64 so the workflow step
stays a one-liner; launcher_v122.py decompresses and runs it with this file's path.
"""
import base64
import sys
import zlib
from pathlib import Path

# Windows runners use cp1252 stdout; the patch prints Persian headings.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
blob = (ROOT / "scripts" / "launcher_v122.b64").read_text(encoding="ascii")
code = zlib.decompress(base64.b64decode("".join(blob.split()))).decode("utf-8")
here = str(ROOT / "scripts" / "launcher_v122.py")
exec(compile(code, here, "exec"), {"__file__": here, "__name__": "__main__"})

# v1.0.23: after the theme patch, apply the visual fixes patch in a child process so a
# failure stops the build with its own exit code.
import subprocess

_next = ROOT / "scripts" / "launcher_v123.py"
if _next.is_file():
    raise SystemExit(subprocess.call([sys.executable, str(_next)]))
