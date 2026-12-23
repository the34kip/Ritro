#!/usr/bin/env python3
"""Ritro Launcher v1.0.22 source patch loader (idempotent). Run from the repo root.

The patch itself is kept compressed in scripts/launcher_v122.b64 so the workflow step
stays a one-liner; launcher_v122.py decompresses and runs it with this file's path.
"""
import base64
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
blob = (ROOT / "scripts" / "launcher_v122.b64").read_text(encoding="ascii")
code = zlib.decompress(base64.b64decode("".join(blob.split()))).decode("utf-8")
here = str(ROOT / "scripts" / "launcher_v122.py")
exec(compile(code, here, "exec"), {"__file__": here, "__name__": "__main__"})
