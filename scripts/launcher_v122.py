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

# v1.0.23: after the theme patch, apply the visual fixes patch in a child process.
import subprocess

_rc = 0
_next = ROOT / "scripts" / "launcher_v123.py"
if _next.is_file():
    _rc = subprocess.call([sys.executable, str(_next)])

# v1.0.23 fix: FavItem needs the steam_appid field (the v1.0.23 patch skipped it
# when another struct already carried the marker). Runs before exit so it applies.
_st = ROOT / "Launcher" / "src" / "store.rs"
if _st.is_file():
    _t = _st.read_text(encoding="utf-8")
    _i = _t.find("pub struct FavItem {")
    if _i >= 0:
        _j = _t.find("\n}\n", _i)
        if _j > _i:
            _block = _t[_i:_j]
            if "steam_appid" not in _block:
                _add = "\n    /// v1.0.23: Steam App ID so the launcher can load the cover from jsDelivr.\n    #[serde(default)]\n    pub steam_appid: i64,"
                _st.write_text(_t[:_j] + _add + _t[_j:], encoding="utf-8")
                print("patched: FavItem.steam_appid")
            else:
                print("ok (already): FavItem.steam_appid")

# v1.0.24: virtual LAN + offline mode source bundle (idempotent).
_next2 = ROOT / "scripts" / "launcher_v124.py"
if _next2.is_file():
    _rc2 = subprocess.call([sys.executable, str(_next2)])
    if _rc2 != 0:
        _rc = _rc2

raise SystemExit(_rc)
