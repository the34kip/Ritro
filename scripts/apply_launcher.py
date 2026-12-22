#!/usr/bin/env python3
"""Apply the launcher source sync archive committed under sync/launcher2 onto Launcher/.

Archive: lzma-compressed tar (tar.xz), stored as base64 split into
sync/launcher2/partNNN.b64 next to sync/launcher2/manifest.json.
The manifest lists sha256 of the decoded archive and of every part file.

The archive (r115-launcher) holds the current launcher source:
build.rs, src/main.rs, src/api.rs, src/store.rs, src/download.rs, src/detect.rs,
src/install.rs. Other launcher files (Cargo.toml, installer, assets, untouched
modules) stay as they are in the repo. Brand PNGs and the icon are copied from
the site's own brand files already in this repo. Idempotent: identical files are
skipped.
"""
import base64
import glob
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYNC = os.path.join(ROOT, "sync", "launcher2")
TARGET = os.path.join(ROOT, "Launcher")


def fail(msg):
    print("APPLY_LAUNCHER_FAIL: " + msg, file=sys.stderr)
    sys.exit(1)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def load_archive():
    mp = os.path.join(SYNC, "manifest.json")
    if not os.path.isfile(mp):
        fail("sync/launcher2/manifest.json missing")
    with open(mp, encoding="utf-8") as fh:
        manifest = json.load(fh)
    parts = sorted(glob.glob(os.path.join(SYNC, "part*.b64")))
    want = manifest.get("parts_sha256") or []
    declared = manifest.get("parts")
    if declared is not None and len(parts) != int(declared):
        fail("manifest expects %s parts, found %d" % (declared, len(parts)))
    if not parts:
        fail("no sync/launcher2/part*.b64 files")
    if want and len(parts) != len(want):
        fail("expected %d parts, found %d" % (len(want), len(parts)))
    chunks = []
    for idx, p in enumerate(parts):
        raw = open(p, "rb").read()
        if idx < len(want) and sha256_bytes(raw) != want[idx]:
            fail("part hash mismatch: %s" % os.path.basename(p))
        chunks.append(raw.decode("ascii").strip())
    try:
        data = base64.b64decode("".join(chunks), validate=True)
    except Exception as exc:
        fail("base64 decode failed: %s" % exc)
    got = sha256_bytes(data)
    if got != manifest.get("sha256"):
        fail("sha256 mismatch: got %s, manifest %s" % (got, manifest.get("sha256")))
    print("launcher archive verified: %d bytes, sha256=%s, parts=%d" % (len(data), got, len(parts)))
    return data, manifest


def extract(data):
    try:
        raw = lzma.decompress(data)
    except Exception as exc:
        fail("lzma decompress failed: %s" % exc)
    tmp = tempfile.mkdtemp(prefix="ritro-launcher-sync-")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
        for m in tf.getmembers():
            name = m.name.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                fail("unsafe tar member: %s" % m.name)
            if m.issym() or m.islnk():
                fail("links not allowed in archive: %s" % m.name)
        tf.extractall(tmp, filter="data")
    return tmp


def copy_overlay(tmp):
    os.makedirs(TARGET, exist_ok=True)
    copied = skipped = 0
    for dirpath, _, files in os.walk(tmp):
        for name in files:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, tmp)
            dst = os.path.join(TARGET, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.isfile(dst) and open(dst, "rb").read() == open(full, "rb").read():
                skipped += 1
                continue
            shutil.copyfile(full, dst)
            copied += 1
    print("launcher files: %d updated, %d already up to date" % (copied, skipped))


fixups_applied = 0


def apply_fixups():
    """Small compile fixes layered on top of the stock r115 archive (kept idempotent)."""
    fixes = [
        ("src/install.rs", "manifest.overwritten.push(rel_s);", "manifest.overwritten.push(rel_s.clone());"),
        ("src/install.rs", "manifest.added.push(rel_s);", "manifest.added.push(rel_s.clone());"),
    ]
    for rel, old, new in fixes:
        p = os.path.join(TARGET, rel)
        text = open(p, encoding="utf-8").read()
        if new in text:
            continue
        if old not in text:
            fail("fixup anchor missing in %s: %s" % (rel, old))
        text = text.replace(old, new, 1)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        print("fixup applied: %s" % rel)


def copy_brand_assets():
    """The launcher brand files come from the site's own brand assets already in the
    repo (the same cat, RITROHUB logotype and cat-tile favicon the site serves)."""
    site_front = os.path.join(ROOT, "Ritrohub", "ritrohub", "RitroHUB.ir", "frontend")
    pairs = [
        (
            os.path.join(site_front, "static", "assets", "brand", "ritrohub-cat.png"),
            os.path.join(TARGET, "assets", "brand", "cat.png"),
        ),
        (
            os.path.join(site_front, "static", "assets", "brand", "ritrohub-logo.png"),
            os.path.join(TARGET, "assets", "brand", "logo.png"),
        ),
        (
            os.path.join(site_front, "static", "favicon.ico"),
            os.path.join(TARGET, "assets", "icon.ico"),
        ),
    ]
    copied = 0
    for src, dst in pairs:
        if not os.path.isfile(src) or os.path.getsize(src) == 0:
            print("brand source missing, keeping repo file: %s" % os.path.relpath(src, ROOT))
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        data = open(src, "rb").read()
        if os.path.isfile(dst) and open(dst, "rb").read() == data:
            continue
        with open(dst, "wb") as fh:
            fh.write(data)
        copied += 1
    print("brand assets copied from site: %d updated" % copied)


def read_text(rel):
    p = os.path.join(TARGET, rel)
    if not os.path.isfile(p) or os.path.getsize(p) == 0:
        fail("verify missing/empty: %s" % rel)
    return open(p, encoding="utf-8").read()


def verify():
    checks = [
        "Cargo.toml",
        "build.rs",
        "src/main.rs",
        "src/api.rs",
        "src/covers.rs",
        "src/detect.rs",
        "src/download.rs",
        "src/store.rs",
        "src/install.rs",
        "src/achievements.rs",
        "src/shaping.rs",
        "assets/icon.ico",
        "assets/brand/cat.png",
        "assets/brand/logo.png",
        "installer/installer.iss",
    ]
    for rel in checks:
        p = os.path.join(TARGET, rel)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            fail("verify missing/empty: %s" % rel)
    main = read_text("src/main.rs")
    if "self.covers.want(&url)" not in main:
        fail("main.rs missing cover loader queue in grid")
    if "mod detect;" not in main:
        fail("main.rs missing detect module")
    if "mod install;" not in main:
        fail("main.rs missing install module")
    if "uv_for" not in read_text("src/covers.rs"):
        fail("covers.rs missing aspect helpers")
    build_rs = read_text("build.rs")
    if "RITRO_BUILD_VERSION" not in build_rs:
        fail("build.rs does not read RITRO_BUILD_VERSION")
    iss = read_text("installer/installer.iss")
    if not re.search(r'(?i)subkey\s*:\s*"[^"]*ritro', iss):
        fail('installer.iss missing registry Subkey "ritro"')
    if "RitroLauncher-Setup" not in iss:
        fail("installer.iss missing RitroLauncher-Setup output name")
    print("verify ok: %d key files present and non-empty" % len(checks))


def main():
    data, manifest = load_archive()
    tmp = extract(data)
    try:
        copy_overlay(tmp)
        apply_fixups()
        copy_brand_assets()
        verify()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("APPLY_LAUNCHER_OK release=%s" % manifest.get("release"))


if __name__ == "__main__":
    main()
