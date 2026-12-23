#!/usr/bin/env python3
"""Ritro Launcher v1.0.24 bundle loader (idempotent). Run from anywhere in the repo."""
import base64
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
EXPECT = "1ebea7a3a9ffdc913e667a3fc9445b42a27320b6184e1ab747b6ffaefad23e7c"


def git(*args):
    return subprocess.call(["git", *args], cwd=str(ROOT))


def main():
    mainp = ROOT / "Launcher" / "src" / "main.rs"
    sm = ROOT / "Launcher" / "src" / "steamui.rs"
    # v1.0.24 fix: steamui uses Instant for the offline chip.
    if sm.is_file():
        st = sm.read_text(encoding="utf-8")
        if "use std::time::Instant;" not in st:
            st = st.replace(
                "use std::path::{Path, PathBuf};",
                "use std::path::{Path, PathBuf};\nuse std::time::Instant;",
                1,
            )
            sm.write_text(st, encoding="utf-8")
            print("v124 fix: steamui Instant import")
    if not (mainp.is_file() and "mod netplay;" in mainp.read_text(encoding="utf-8")):
        sc = ROOT / "scripts"
        names = ["c01a", "c01b", "c01c", "c01d", "c02", "c03", "c04", "c05", "c06", "c07"]
        parts = []
        for nm in names:
            p = sc / ("launcher_v124.%s.b64" % nm)
            if not p.is_file():
                print("v124: missing chunk %s" % p.name)
                return 1
            parts.append(p.read_text(encoding="ascii").strip())
        raw = gzip.decompress(base64.b64decode("".join(parts)))
        if hashlib.sha256(raw).hexdigest() != EXPECT:
            print("v124: bundle sha256 mismatch")
            return 1
        bundle = json.loads(raw.decode("utf-8"))
        patch_file = ROOT / "tmp" / "launcher_v124.patch"
        patch_file.parent.mkdir(parents=True, exist_ok=True)
        patch_file.write_text(bundle["patch"], encoding="utf-8")
        rc = git("apply", "--whitespace=nowarn", str(patch_file))
        if rc != 0:
            print("v124: git apply failed with %d" % rc)
            return rc
        tile = base64.b64decode(bundle["tile_b64"])
        for rel in [
            "Launcher/assets/brand/bg-tile.jpg",
            "Ritrohub/ritrohub/RitroHUB.ir/frontend/static/assets/brand/bg-tile.jpg",
        ]:
            p = ROOT / rel
            if p.parent.is_dir():
                p.write_bytes(tile)
                print("v124: tile ->", rel)
    git("config", "user.name", "pally-launcher")
    git("config", "user.email", "pally-launcher@users.noreply.github.com")
    git("add", "-A", "Launcher/src")
    if subprocess.call(["git", "diff", "--cached", "--quiet"], cwd=str(ROOT)) != 0:
        git("commit", "-m", "ci(launcher): v1.0.24 fix steamui Instant import")
        if git("push", "origin", "HEAD:main") != 0:
            git("pull", "--rebase", "origin", "main")
            git("push", "origin", "HEAD:main")
    print("v124: applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
