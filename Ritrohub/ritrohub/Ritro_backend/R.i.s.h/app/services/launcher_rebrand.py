"""Rebrand open-source mod-manager launchers for RitroHub (release 54).

The owner's ask (release 54, clarification): the automatic pipeline should also bring the
mod-manager launchers onto the site — rename a modifiable (open-source) one to
«ریترو + <name>», point it at the Ritro site, and link closed ones in Tools instead of
touching them.

Rules kept here, pure standard library (``zipfile``, ``json``, ``pathlib``):

* **Licence first.** Only a licence in ``OPEN_SOURCE_LICENCE_HINTS`` (MIT, Apache, GPL,
  LGPL, AGPL, BSD, MPL, ISC, Unlicense, Zlib, CC0, …) allows modification. A missing,
  unknown or proprietary licence is treated as closed: the launcher is only linked.
* **Rebranding is a copy.** ``rebrand_archive`` never changes the input file: it extracts
  a copy (rejecting path traversal), renames the top-level folder and any file/folder whose
  name contains the old name to the new one, patches JSON config keys that point at a
  server (``api_base``, ``site_url``, ``server_url``, ``base_url``, ``api_url``) to the
  Ritro site, replaces the old display name in small text/config files, and writes a
  ``ritro_launcher.json`` next to them recording where it came from and where it points.
  The result is a new zip whose single top-level folder is «ریترو <name>».
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

REBRAND_PREFIX = "ریترو"

# Substrings (lowercase) that mean a licence allows modification.
OPEN_SOURCE_LICENCE_HINTS = (
    "mit", "apache", "gpl", "lgpl", "agpl", "bsd", "mpl", "mozilla", "isc", "zlib",
    "unlicense", "cc0", "public domain", "artistic", "wtfpl",
)
CLOSED_LICENCE_HINTS = (
    "proprietary", "closed", "all rights reserved", "eula", "non-commercial", "freeware",
)

TEXT_EXTENSIONS = {".json", ".ini", ".cfg", ".conf", ".txt", ".xml", ".yaml", ".yml",
                   ".toml", ".md", ".properties"}
MAX_TEXT_BYTES = 512 * 1024

# JSON keys that hold a server address the launcher talks to.
SERVER_KEY_RE = re.compile(r"(api[_-]?base|api[_-]?url|site[_-]?url|server[_-]?url|base[_-]?url|homepage)",
                           re.IGNORECASE)

# Launchers the tick considers by default. Only the open-source ones are downloaded and
# rebranded; the closed one is placed in Tools as a link (per the owner's rule).
DEFAULT_LAUNCHERS = (
    {
        "name": "Mod Organizer 2",
        "repo": "ModOrganizer2/modorganizer",
        "license": "GPL-3.0",
        "homepage": "https://www.modorganizer.org/",
        "open_source": True,
    },
    {
        "name": "r2modman",
        "repo": "ebkr/r2modmanPlus",
        "license": "MIT",
        "homepage": "https://thunderstore.io/c/lethal-company/p/ebkr/r2modman/",
        "open_source": True,
    },
    {
        "name": "CurseForge App",
        "repo": "",
        "license": "proprietary",
        "homepage": "https://www.curseforge.com/download-app",
        "open_source": False,
    },
)


def licence_allows_modification(licence: str | None) -> bool:
    """True only for a licence we recognise as open source; unknown means no."""
    text = str(licence or "").strip().lower()
    if not text:
        return False
    if any(hint in text for hint in CLOSED_LICENCE_HINTS):
        return False
    return any(hint in text for hint in OPEN_SOURCE_LICENCE_HINTS)


def rebranded_name(old_name: str) -> str:
    """«ریترو + name» with one space, as the owner wrote it."""
    clean = " ".join(str(old_name or "").split())
    if clean.startswith(REBRAND_PREFIX + " "):
        return clean
    return f"{REBRAND_PREFIX} {clean}".strip()


def _safe_member(name: str) -> bool:
    path = Path(name)
    if path.is_absolute():
        return False
    return ".." not in path.parts


def _rename_part(part: str, old_name: str, new_name: str) -> str:
    """Rename one path part when it carries the old launcher name."""
    if old_name and old_name.lower() in part.lower():
        return re.sub(re.escape(old_name), new_name, part, flags=re.IGNORECASE)
    return part


def _patch_json_text(text: str, old_name: str, new_name: str, site_url: str) -> tuple[str, bool]:
    try:
        data = json.loads(text)
    except Exception:
        return text, False
    changed = [False]

    def walk(node):
        if isinstance(node, dict):
            for key, value in list(node.items()):
                if isinstance(value, str):
                    updated = value
                    if old_name and old_name.lower() in updated.lower():
                        updated = re.sub(re.escape(old_name), new_name, updated, flags=re.IGNORECASE)
                    if SERVER_KEY_RE.search(str(key)) and updated.lower().startswith(("http://", "https://")):
                        updated = site_url.rstrip("/") + ("/api" if "api" in str(key).lower() else "")
                    if updated != value:
                        node[key] = updated
                        changed[0] = True
                else:
                    walk(value)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                if isinstance(value, str):
                    updated = value
                    if old_name and old_name.lower() in updated.lower():
                        updated = re.sub(re.escape(old_name), new_name, updated, flags=re.IGNORECASE)
                    if updated != value:
                        node[index] = updated
                        changed[0] = True
                else:
                    walk(value)

    walk(data)
    if not changed[0]:
        return text, False
    return json.dumps(data, ensure_ascii=False, indent=2), True


def rebrand_archive(src_zip: str | Path, out_zip: str | Path, *, old_name: str,
                    site_url: str, new_name: str | None = None) -> dict:
    """Copy a launcher zip under «ریترو <name>», patch its configs to the Ritro site.

    Returns ``{"out_path", "new_name", "files_renamed", "configs_patched", "files"}``.
    Safe by construction: the source archive is never touched; a member that escapes the
    extraction folder is skipped.
    """
    src = Path(src_zip)
    target_name = new_name or rebranded_name(old_name)
    result = {"out_path": str(out_zip), "new_name": target_name, "files_renamed": [],
              "configs_patched": [], "files": []}
    if not src.exists():
        raise FileNotFoundError(f"launcher archive not found: {src}")

    with tempfile.TemporaryDirectory(prefix="ritro-launcher-") as tmp:
        root = Path(tmp) / "work"
        root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(src, "r") as archive:
            for info in archive.infolist():
                if info.is_dir() or not _safe_member(info.filename):
                    continue
                destination = root / info.filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info, "r") as source, destination.open("wb") as sink:
                    shutil.copyfileobj(source, sink)

        # Rename files and folders that carry the old launcher name.
        for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if not path.exists():
                continue
            new_part = _rename_part(path.name, old_name, target_name)
            if new_part != path.name:
                renamed = path.with_name(new_part)
                if not renamed.exists():
                    path.rename(renamed)
                    result["files_renamed"].append(str(renamed.relative_to(root)))
                else:
                    result["files_renamed"].append(str(path.relative_to(root)))

        # Patch small text/config files and write the Ritro launcher marker.
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix not in TEXT_EXTENSIONS:
                continue
            try:
                if path.stat().st_size > MAX_TEXT_BYTES:
                    continue
                original = path.read_text(encoding="utf-8")
            except Exception:
                continue
            updated = original
            if suffix == ".json":
                updated, changed = _patch_json_text(original, old_name, target_name, site_url)
                if changed:
                    result["configs_patched"].append(str(path.relative_to(root)))
            elif old_name and old_name.lower() in updated.lower():
                updated = re.sub(re.escape(old_name), target_name, updated, flags=re.IGNORECASE)
                result["configs_patched"].append(str(path.relative_to(root)))
            if updated != original:
                try:
                    path.write_text(updated, encoding="utf-8")
                except Exception:
                    continue

        marker = {
            "name": target_name,
            "original_name": old_name,
            "site_url": site_url.rstrip("/"),
            "api_base": site_url.rstrip("/") + "/api",
            "rebranded_by": "RitroHub",
        }
        (root / "ritro_launcher.json").write_text(
            json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")

        # Pack under one top-level folder named after the rebranded launcher.
        out = Path(out_zip)
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(root)
                arcname = str(Path(target_name) / relative).replace("\\", "/")
                archive.write(path, arcname)
                result["files"].append(arcname)
    return result


def plan_launcher(entry: dict, site_url: str) -> dict:
    """Decide what the pipeline may do with one launcher entry.

    ``kind`` is ``rebrand`` (open-source: download, rename, point to Ritro) or ``link``
    (closed/unknown licence: only a Tools listing pointing at its official page).
    """
    licence = str(entry.get("license") or "")
    allowed = licence_allows_modification(licence) and bool(entry.get("open_source", True))
    name = str(entry.get("name") or "").strip()
    if allowed:
        return {
            "kind": "rebrand",
            "name": name,
            "new_name": rebranded_name(name),
            "license": licence,
            "repo": str(entry.get("repo") or ""),
            "homepage": str(entry.get("homepage") or ""),
            "site_url": site_url.rstrip("/"),
        }
    return {
        "kind": "link",
        "name": name,
        "new_name": name,
        "license": licence,
        "repo": str(entry.get("repo") or ""),
        "homepage": str(entry.get("homepage") or ""),
        "site_url": site_url.rstrip("/"),
    }
