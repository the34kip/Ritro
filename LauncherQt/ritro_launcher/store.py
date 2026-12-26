"""Local JSON state: favourites, installed games, queue, wishlist, playtime, caches."""
from __future__ import annotations

import copy
import json
import threading
import time
from pathlib import Path
from typing import Any

from . import paths

# Parsed JSON cache keyed by file mtime/size: every page rendering pass used to
# re-read and re-parse favourites/installed/playtime from disk on the UI thread.
_JSON_CACHE: dict[str, tuple[tuple[int, int], Any]] = {}
_JSON_LOCK = threading.RLock()


def _read_json(path: Path, default: Any) -> Any:
    key = str(path)
    try:
        st = path.stat()
    except OSError:
        with _JSON_LOCK:
            _JSON_CACHE.pop(key, None)
        return copy.deepcopy(default)
    sig = (st.st_mtime_ns, st.st_size)
    with _JSON_LOCK:
        hit = _JSON_CACHE.get(key)
        if hit is not None and hit[0] == sig:
            return copy.deepcopy(hit[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(default)
    with _JSON_LOCK:
        _JSON_CACHE[key] = (sig, copy.deepcopy(data))
    return data


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    try:
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        sig = (0, 0)
    with _JSON_LOCK:
        _JSON_CACHE[str(path)] = (sig, copy.deepcopy(value))


def _file(name: str) -> Path:
    return paths.app_data_dir() / name


def load_favs() -> list[dict[str, Any]]:
    data = _read_json(_file("favourites.json"), [])
    return data if isinstance(data, list) else []


def save_favs(items: list[dict[str, Any]]) -> None:
    _write_json(_file("favourites.json"), items)


def load_installed() -> list[dict[str, Any]]:
    data = _read_json(_file("installed.json"), [])
    return data if isinstance(data, list) else []


def save_installed(items: list[dict[str, Any]]) -> None:
    _write_json(_file("installed.json"), items)


def load_wishlist() -> list[dict[str, Any]]:
    data = _read_json(_file("wishlist.json"), [])
    return data if isinstance(data, list) else []


def save_wishlist(items: list[dict[str, Any]]) -> None:
    _write_json(_file("wishlist.json"), items)


def load_queue() -> list[dict[str, Any]]:
    data = _read_json(_file("queue.json"), [])
    return data if isinstance(data, list) else []


def save_queue(items: list[dict[str, Any]]) -> None:
    _write_json(_file("queue.json"), items)


def load_jobs() -> list[dict[str, Any]]:
    data = _read_json(_file("jobs.json"), [])
    return data if isinstance(data, list) else []


def save_jobs(items: list[dict[str, Any]]) -> None:
    _write_json(_file("jobs.json"), items)


def load_playtime() -> list[dict[str, Any]]:
    data = _read_json(_file("playtime.json"), [])
    return data if isinstance(data, list) else []


def save_playtime(records: list[dict[str, Any]]) -> None:
    _write_json(_file("playtime.json"), records)


def record_key(path: str) -> str:
    return (path or "").strip().replace("\\", "/").lower()


def now_unix() -> int:
    return int(time.time())


def playtime_seconds(records: list[dict[str, Any]], path: str) -> int:
    key = record_key(path)
    for r in records:
        if record_key(str(r.get("path", ""))) == key:
            return int(r.get("seconds") or 0)
    return 0


def add_playtime(records: list[dict[str, Any]], path: str, title: str, seconds: int) -> None:
    key = record_key(path)
    if not key:
        return
    now = now_unix()
    for r in records:
        if record_key(str(r.get("path", ""))) == key:
            r["seconds"] = int(r.get("seconds") or 0) + max(0, int(seconds))
            r["runs"] = int(r.get("runs") or 0) + 1
            r["last_played"] = now
            if not str(r.get("title") or "").strip() and title:
                r["title"] = title
            return
    records.append({"path": path, "title": title, "seconds": max(0, int(seconds)), "runs": 1, "last_played": now})


def format_playtime(seconds: int, lang: str = "fa") -> str:
    if seconds <= 0:
        return ""
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    if lang == "en":
        if h:
            return f"{h}h {m}m" if m else f"{h}h"
        return f"{m}m" if m else f"{max(s, 1)}s"
    if lang == "ru":
        if h:
            return f"{h} ч {m} мин" if m else f"{h} ч"
        return f"{m} мин" if m else f"{max(s, 1)} сек"
    fdigits = lambda text: "".join(chr(0x06F0 + (ord(c) - 48)) if "0" <= c <= "9" else c for c in text)
    if h > 0:
        raw = f"{h} ساعت و {m} دقیقه" if m > 0 else f"{h} ساعت"
    elif m > 0:
        raw = f"{m} دقیقه"
    else:
        raw = f"{max(s, 1)} ثانیه"
    return fdigits(raw)


def cache_write(name: str, text: str) -> None:
    p = paths.cache_dir() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        p.write_text(text, encoding="utf-8")
    except OSError:
        pass


def cache_read(name: str) -> str:
    try:
        return (paths.cache_dir() / name).read_text(encoding="utf-8")
    except OSError:
        return ""


def cache_clear(name: str) -> None:
    try:
        (paths.cache_dir() / name).unlink()
    except OSError:
        pass


def installed_library_items(installed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Shape installed entries for POST /api/launcher/library/sync."""
    out: list[dict[str, Any]] = []
    for item in installed:
        out.append(
            {
                "listing_id": int(item.get("id") or 0),
                "steam_appid": int(item.get("steam_appid") or 0),
                "slug": str(item.get("slug") or ""),
                "title": str(item.get("title") or ""),
                "kind": str(item.get("kind") or "game") or "game",
                "version": str(item.get("version") or ""),
                "source": str(item.get("source") or "launcher"),
            }
        )
    return out
