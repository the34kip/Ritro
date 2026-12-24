"""Ritro license layer (launcher side).

The installed game folder is never touched or duplicated. A license is recorded on the
Ritro server for the signed-in account, and a tiny token file (.ritro-license.json,
~250 bytes) is written next to the game executable so the launcher can show the
licensed state offline and the site/mobile can verify the same license id.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

from .api import ApiError

LICENSE_FILE = ".ritro-license.json"


def game_dir(entry: dict[str, Any]) -> Optional[Path]:
    """Folder of the installed game (directory of the exe, or the stored path)."""
    exe = str(entry.get("file") or "").strip()
    raw = str(entry.get("path") or "").strip()
    if raw:
        p = Path(raw)
        if p.suffix.lower() == ".exe":
            return p.parent
        if p.is_dir():
            return p
        if exe:
            return p
    if exe:
        p = Path(exe)
        return p.parent if p.suffix.lower() == ".exe" else p
    return None


def license_path(entry: dict[str, Any]) -> Optional[Path]:
    d = game_dir(entry)
    return (d / LICENSE_FILE) if d is not None else None


def read_license(entry: dict[str, Any]) -> Optional[dict[str, Any]]:
    p = license_path(entry)
    if p is None:
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data.get("license_id") else None
    except (OSError, ValueError):
        return None


def has_license(entry: dict[str, Any]) -> bool:
    lic = read_license(entry)
    if not lic:
        return False
    slug = str(entry.get("slug") or "")
    if slug and lic.get("slug") and str(lic.get("slug")) != slug:
        return False
    expires = lic.get("expires_at")
    if isinstance(expires, (int, float)) and expires > 0 and expires < time.time():
        return False
    return True


def write_license(entry: dict[str, Any], payload: dict[str, Any]) -> Optional[Path]:
    p = license_path(entry)
    if p is None:
        return None
    record = {
        "license_id": payload.get("license_id") or payload.get("id") or "",
        "token": payload.get("token") or payload.get("license_token") or "",
        "slug": str(entry.get("slug") or payload.get("slug") or ""),
        "title": str(entry.get("title") or payload.get("title") or ""),
        "steam_appid": int(entry.get("steam_appid") or payload.get("steam_appid") or 0),
        "account": payload.get("account") or payload.get("username") or "",
        "issued_at": int(payload.get("issued_at") or time.time()),
    }
    if payload.get("expires_at"):
        record["expires_at"] = payload.get("expires_at")
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return p
    except OSError:
        return None


def activate(api, entry: dict[str, Any], account: str = "") -> dict[str, Any]:
    """Ask the server for a license for this account + game and store the local token."""
    body = {
        "slug": str(entry.get("slug") or ""),
        "title": str(entry.get("title") or ""),
        "steam_appid": int(entry.get("steam_appid") or 0),
        "listing_id": int(entry.get("id") or 0),
    }
    try:
        resp = api.post("/api/launcher/licenses/activate", body)
    except ApiError:
        raise
    if not isinstance(resp, dict):
        resp = {}
    lic = resp.get("license") if isinstance(resp.get("license"), dict) else resp
    if not lic.get("license_id") and not lic.get("id"):
        raise ApiError("سرور لایسنس برنگرداند", 500)
    merged = dict(lic)
    merged.setdefault("account", account)
    if not write_license(entry, merged):
        raise ApiError("فایل لایسنس کنار بازی نوشته نشد", 0)
    return merged


def remove_license(entry: dict[str, Any]) -> bool:
    p = license_path(entry)
    if p is None or not p.is_file():
        return False
    try:
        p.unlink()
        return True
    except OSError:
        return False
