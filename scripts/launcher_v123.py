#!/usr/bin/env python3
"""Ritro Launcher v1.0.23 patch loader (idempotent). Run from the repo root.

The v1.0.23 source patch and the new 512px cat tile travel together, lzma-compressed
and base64-split over scripts/launcher_v123.p1..p4.b64 (text only in the repo).
This loader checks every part and the bundle hash, writes the tile to the launcher
and the site brand folders, then runs the patch.
"""
import base64
import hashlib
import lzma
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
PARTS = [
    ("launcher_v123.p1.b64", "7e509911da5fc81a518fa760b4dfde0b73de1d4f6fd19a62cffdb53f4a275818"),
    ("launcher_v123.p2.b64", "5075fdf6990c1f0b819640f6fbfda0de1b455a8139571fe7beaa8626090d5ad1"),
    ("launcher_v123.p3.b64", "5adee8f44ee0011667c325a7177aa0a8f40d1ffea4bb4e12f2c7281c6a8eb889"),
    ("launcher_v123.p4.b64", "a994e9031884471e0ddf7fc6f6dbf0b94f18d4d4993ebcb385c207772015e0e9"),
]
chunks = []
for name, want in PARTS:
    raw = (ROOT / "scripts" / name).read_text(encoding="ascii")
    clean = "".join(raw.split())
    got = hashlib.sha256(clean.encode("ascii")).hexdigest()
    if got != want:
        print("L123_PART_BAD: %s sha256=%s" % (name, got), file=sys.stderr)
        sys.exit(1)
    chunks.append(clean)
bundle = lzma.decompress(base64.b64decode("".join(chunks)))
if hashlib.sha256(bundle).hexdigest() != "c0374d470b04ec5c4aa9b1db7be126c34216a9a7890c2693f8479c2fe8fe9b28":
    print("L123_BUNDLE_BAD", file=sys.stderr)
    sys.exit(1)
code, tile = bundle.split(b"\x00RITRO_TILE\x00", 1)
for rel in (
    "Launcher/assets/brand/bg-tile.jpg",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/static/assets/brand/bg-tile.jpg",
):
    p = ROOT / rel
    if not p.is_file() or p.read_bytes() != tile:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(tile)
        print("tile written: " + rel)
    else:
        print("ok (already): tile " + rel)
here = str(ROOT / "scripts" / "launcher_v123.py")
exec(compile(code.decode("utf-8"), here, "exec"), {"__file__": here, "__name__": "__main__"})
