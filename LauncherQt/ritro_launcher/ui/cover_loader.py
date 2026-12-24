"""Cover cache: disk cache + Steam CDN art + SteamGridDB fallback."""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import requests
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap

from .. import USER_AGENT
from .. import paths


def steam_art_urls(appid: int) -> list[str]:
    if appid <= 0:
        return []
    base = f"https://shared.steamstatic.com/store_item_assets/steam/apps/{appid}"
    return [
        f"{base}/library_600x900_2x.jpg",
        f"{base}/library_600x900.jpg",
        f"{base}/header.jpg",
        f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900_2x.jpg",
        f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg",
    ]


def steam_hero_urls(appid: int) -> list[str]:
    """Wide art for the hero banners (16:9-ish), then portrait fallbacks."""
    if appid <= 0:
        return []
    base = f"https://shared.steamstatic.com/store_item_assets/steam/apps/{appid}"
    return [
        f"{base}/library_hero.jpg",
        f"{base}/header.jpg",
        f"{base}/capsule_616x353.jpg",
        f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_hero.jpg",
        f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg",
    ]


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _fetch_bytes(urls: list[str], sgdb: Optional[tuple[int, str]], sgdb_key: str) -> Optional[bytes]:
    for url in urls:
        if not url:
            continue
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
            if r.ok and r.content and len(r.content) <= 12 * 1024 * 1024:
                return r.content
        except requests.RequestException:
            continue
    if sgdb and sgdb_key:
        try:
            appid, name = sgdb
            headers = {"Authorization": f"Bearer {sgdb_key}", "User-Agent": USER_AGENT}
            search = requests.get(
                f"https://www.steamgriddb.com/api/v2/search/autocomplete/{quote(name)}",
                headers=headers,
                timeout=15,
            )
            if search.ok:
                data = search.json().get("data") or []
                game_id = data[0].get("id") if data else appid
                if game_id:
                    grids = requests.get(
                        f"https://www.steamgriddb.com/api/v2/grids/steam/{game_id}?dimensions=600x900",
                        headers=headers,
                        timeout=15,
                    )
                    if grids.ok:
                        gdata = grids.json().get("data") or []
                        if gdata:
                            img = requests.get(gdata[0].get("url", ""), timeout=20, headers={"User-Agent": USER_AGENT})
                            if img.ok and img.content:
                                return img.content
        except (requests.RequestException, ValueError, IndexError):
            pass
    return None


class CoverLoader(QObject):
    loaded = Signal(str, QPixmap)
    _raw = Signal(str, bytes)
    _failed = Signal(str)

    def __init__(self, cache_dir: Optional[Path] = None, sgdb_key: str = ""):
        super().__init__()
        self.cache_dir = cache_dir or paths.image_cache_dir()
        self.sgdb_key = sgdb_key
        self._mem: dict[str, QPixmap] = {}
        self._failed_keys: set[str] = set()
        self._pending: set[str] = set()
        self._lock = threading.Lock()
        self._raw.connect(self._on_raw)
        self._failed.connect(self._on_failed)

    def set_sgdb_key(self, key: str) -> None:
        self.sgdb_key = key or ""

    def cached(self, key: str) -> Optional[QPixmap]:
        return self._mem.get(key)

    def _disk_path(self, url: str) -> Path:
        return self.cache_dir / f"{_hash(url)}.img"

    def request(self, key: str, urls: list[str], sgdb: Optional[tuple[int, str]] = None) -> Optional[QPixmap]:
        if not key:
            return None
        pm = self._mem.get(key)
        if pm is not None:
            return pm
        with self._lock:
            if key in self._pending or key in self._failed_keys:
                return None
            kp = self._disk_path(key)
            if kp.is_file():
                data = kp.read_bytes()
                self._pending.add(key)
                self._raw.emit(key, data)
                return None
            self._pending.add(key)
        urls = [u for u in urls if u]
        if not urls:
            with self._lock:
                self._pending.discard(key)
                self._failed_keys.add(key)
            return None
        threading.Thread(target=self._worker, args=(key, urls, sgdb), daemon=True).start()
        return None

    def _worker(self, key: str, urls: list[str], sgdb: Optional[tuple[int, str]]) -> None:
        data: Optional[bytes] = None
        for url in urls:
            p = self._disk_path(url)
            if p.is_file():
                try:
                    data = p.read_bytes()
                    break
                except OSError:
                    pass
        if data is None:
            data = _fetch_bytes(urls, sgdb, self.sgdb_key)
            if data is not None:
                try:
                    self.cache_dir.mkdir(parents=True, exist_ok=True)
                    for url in urls:
                        self._disk_path(url).write_bytes(data)
                        break
                except OSError:
                    pass
        if data is None:
            self._failed.emit(key)
            return
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self._disk_path(key).write_bytes(data)
        except OSError:
            pass
        self._raw.emit(key, data)

    def _on_raw(self, key: str, data: bytes) -> None:
        pm = QPixmap()
        ok = pm.loadFromData(data)
        with self._lock:
            self._pending.discard(key)
            if not ok:
                self._failed_keys.add(key)
        if ok:
            self._mem[key] = pm
            self.loaded.emit(key, pm)

    def _on_failed(self, key: str) -> None:
        with self._lock:
            self._pending.discard(key)
            self._failed_keys.add(key)
