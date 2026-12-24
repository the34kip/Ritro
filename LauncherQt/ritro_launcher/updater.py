"""GitHub self-update: check releases and install a newer Setup quietly."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

import requests

from . import APP_VERSION, USER_AGENT

REPO = "the34kip/Ritro"
RELEASES_URL = f"https://api.github.com/repos/{REPO}/releases"


def parse_version(text: str) -> tuple[int, ...]:
    raw = (text or "").strip()
    for prefix in ("launcher-qt-v", "launcher-v", "v"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    parts: list[int] = []
    for chunk in raw.split("."):
        digits = "".join(c for c in chunk if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) if parts else (0,)


def is_newer(candidate: str, current: str = APP_VERSION) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    n = max(len(a), len(b))
    a += (0,) * (n - len(a))
    b += (0,) * (n - len(b))
    return a > b


def check_latest(current: str = APP_VERSION) -> Optional[dict[str, Any]]:
    """Returns {tag, version, url, asset_url, notes} when a newer Qt launcher exists."""
    try:
        r = requests.get(
            RELEASES_URL,
            params={"per_page": 30},
            headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
            timeout=15,
        )
    except requests.RequestException:
        return None
    if not r.ok:
        return None
    try:
        releases = r.json()
    except ValueError:
        return None
    if not isinstance(releases, list):
        return None
    best: Optional[dict[str, Any]] = None
    best_ver: tuple[int, ...] = ()
    for rel in releases:
        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
            continue
        tag = str(rel.get("tag_name") or "")
        if not tag.startswith("launcher-qt-v"):
            continue
        ver = parse_version(tag)
        if best is None or ver > best_ver:
            asset_url = ""
            for a in rel.get("assets") or []:
                name = str(a.get("name") or "").lower()
                if name.endswith("setup.exe") and "qt" in name:
                    asset_url = str(a.get("browser_download_url") or "")
                    break
            if not asset_url:
                for a in rel.get("assets") or []:
                    name = str(a.get("name") or "").lower()
                    if name.endswith("setup.exe") or name.endswith(".exe"):
                        asset_url = str(a.get("browser_download_url") or "")
                        break
            best = {
                "tag": tag,
                "version": ".".join(str(x) for x in ver),
                "url": str(rel.get("html_url") or ""),
                "asset_url": asset_url,
                "notes": str(rel.get("body") or ""),
            }
            best_ver = ver
    if best and is_newer(best["version"], current):
        return best
    return None


def download_and_run(asset_url: str) -> str:
    if not asset_url:
        raise ValueError("لینک فایل نصب خالی است.")
    tmp = Path(tempfile.gettempdir()) / "RitroLauncherQt-Setup.exe"
    r = requests.get(asset_url, headers={"User-Agent": USER_AGENT}, timeout=(15, 600), stream=True)
    r.raise_for_status()
    with open(tmp, "wb") as fh:
        for chunk in r.iter_content(chunk_size=128 * 1024):
            if chunk:
                fh.write(chunk)
    args = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    if sys.platform == "win32":
        subprocess.Popen([str(tmp), *args])
        return "به‌روزرسانی شروع شد؛ برنامه دوباره باز می‌شود."
    os.chmod(tmp, 0o755)
    return f"فایل به‌روزرسانی ذخیره شد: {tmp}"
