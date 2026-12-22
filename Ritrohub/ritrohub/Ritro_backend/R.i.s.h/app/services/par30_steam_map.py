"""Par30Games -> Steam App ID map (release 108).

``scripts/match_par30_steam.py`` walks the Par30Games listing pages, matches each
post title to a Steam game and writes ``data/par30_steam_map.json``::

    {"generated_at": "...", "count": 46,
     "matches": [{"title": "Hollow Knight", "url": "https://par30games.net/8701/...",
                  "appid": 367520, "steam_name": "Hollow Knight", "score": 100}, ...]}

This module reads that file (path overridable with ``PAR30_STEAM_MAP_PATH``, cached by
file mtime/size so a fresh matcher run is picked up without a restart) and answers
"which Steam App ID belongs to this Par30Games post?" by post URL first, then by title.
The crawler and the link importer consult it before their own title lookup, so a post
the matcher already resolved always gets its App ID from the map; when the map is
missing, empty or has no row for the post, the caller falls back to the existing lookup.
Nothing here touches the network or the database and every public function is
dependency-free and never raises.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

MAP_PATH_ENV = "PAR30_STEAM_MAP_PATH"
DEFAULT_RELATIVE_PATH = "data/par30_steam_map.json"
BACKEND_ROOT = Path(__file__).resolve().parents[2]

_CACHE: dict[str, tuple[tuple[int, int], dict]] = {}
_PUNCT_RE = re.compile(r"[^\w\s]+", re.UNICODE)
_WS_RE = re.compile(r"\s+")
_FA_DIGITS = str.maketrans({
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
})


def default_map_path() -> Path:
    raw = str(os.getenv(MAP_PATH_ENV) or "").strip()
    if raw:
        path = Path(raw)
        return path if path.is_absolute() else (BACKEND_ROOT / path)
    return BACKEND_ROOT / DEFAULT_RELATIVE_PATH


def normalize_url(value) -> str:
    """Comparison form of a post URL: host (no www, no scheme) + path, no query or slash.

    The scheme is dropped too, so an http link and its https form match the same row.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return text.rstrip("/").lower()
    host = (parts.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return text.rstrip("/").lower()
    path = unquote(parts.path or "").rstrip("/")
    return f"{host}{path}".lower()


def normalize_title(value) -> str:
    """Title comparison form: Persian digits unify, punctuation and runs of space dropped."""
    text = str(value or "").translate(_FA_DIGITS)
    text = text.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    text = unicodedata.normalize("NFKC", text).lower()
    text = _PUNCT_RE.sub(" ", text)
    return _WS_RE.sub(" ", text).strip()


def _as_appid(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def empty_map() -> dict:
    return {"generated_at": "", "count": 0, "by_url": {}, "by_title": {},
            "matches": [], "exists": False, "path": str(default_map_path())}


def parse_map(payload) -> dict:
    """Build the lookup index from the matcher's JSON (tolerates a bare list or dict)."""
    result = empty_map()
    rows: list = []
    if isinstance(payload, dict):
        result["generated_at"] = str(payload.get("generated_at") or "")
        raw_rows = payload.get("matches")
        if isinstance(raw_rows, list):
            rows = raw_rows
    elif isinstance(payload, list):
        rows = payload
    for row in rows:
        if not isinstance(row, dict):
            continue
        appid = _as_appid(row.get("appid"))
        if not appid:
            continue
        title = str(row.get("title") or row.get("steam_name") or "").strip()
        url = str(row.get("url") or "").strip()
        entry = {
            "title": title,
            "url": url,
            "appid": appid,
            "steam_name": str(row.get("steam_name") or title).strip(),
            "score": row.get("score"),
        }
        key_url = normalize_url(url)
        if key_url and key_url not in result["by_url"]:
            result["by_url"][key_url] = appid
        for name in (title, row.get("steam_name")):
            key_title = normalize_title(name)
            if key_title and key_title not in result["by_title"]:
                result["by_title"][key_title] = appid
        result["matches"].append(entry)
    result["count"] = len(result["matches"])
    return result


def load_map(path: Path | str | None = None) -> dict:
    """Read the map file (cached by mtime + size). Missing or broken gives an empty map."""
    target = Path(path) if path is not None else default_map_path()
    key = str(target)
    try:
        stat = target.stat()
    except OSError:
        _CACHE.pop(key, None)
        empty = empty_map()
        empty["path"] = key
        return empty
    signature = (int(stat.st_mtime_ns), int(stat.st_size))
    cached = _CACHE.get(key)
    if cached and cached[0] == signature:
        return cached[1]
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        empty = empty_map()
        empty["path"] = key
        return empty
    result = parse_map(payload)
    result["exists"] = True
    result["path"] = key
    _CACHE[key] = (signature, result)
    return result


def appid_for(*, url: str = "", title: str = "", path: Path | str | None = None) -> int | None:
    """Steam App ID for a Par30Games post from the map, or None when it has no row.

    URL wins over title: two posts can share a game name, but a post URL is unique.
    """
    data = load_map(path)
    key_url = normalize_url(url)
    if key_url and key_url in data["by_url"]:
        return data["by_url"][key_url]
    key_title = normalize_title(title)
    if key_title and key_title in data["by_title"]:
        return data["by_title"][key_title]
    return None


def status(path: Path | str | None = None) -> dict:
    """Small public summary of the map file for the panel."""
    data = load_map(path)
    sample = [{"title": row["title"], "url": row["url"], "appid": row["appid"],
               "steam_name": row["steam_name"]} for row in data["matches"][:20]]
    try:
        modified = Path(data["path"]).stat().st_mtime
    except OSError:
        modified = 0
    return {
        "exists": bool(data["exists"]),
        "path": data["path"],
        "count": int(data["count"]),
        "generated_at": data["generated_at"],
        "modified_at": int(modified) if modified else 0,
        "sample": sample,
    }


__all__ = [
    "DEFAULT_RELATIVE_PATH", "MAP_PATH_ENV", "appid_for", "default_map_path",
    "empty_map", "load_map", "normalize_title", "normalize_url", "parse_map", "status",
]
