"""Cover cache: disk cache + site-parity Steam art slots + SteamGridDB fallback.

Mirrors the site's frontend/src/lib/steamArt.ts (direct Steam CDN per slot, never
mirrored copies): cover library_600x900_2x.jpg, capsule capsule_616x353.jpg,
header header.jpg, hero library_hero_2x.jpg, logo logo.png, plus the site's
SteamGridDB fallbacks and media.cypressgames.ir main-cover rule.
"""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse

import requests
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap

from .. import USER_AGENT
from .. import paths

STEAM_CDN = "https://shared.steamstatic.com/store_item_assets/steam/apps"
CLOUDFLARE_CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps"
MEDIA_HOST = "media.cypressgames.ir"

# Mirrors SGDB_FALLBACK in the site's steamArt.ts (Steam has no art for these).
SGDB_FALLBACK: dict[str, dict[str, str]] = {
    "6900": {"capsule": "https://cdn2.steamgriddb.com/grid/d6d0e2580fc6082a70b4fdb3fe54269f.jpg"},
    "2129530": {"capsule": "https://cdn2.steamgriddb.com/grid/18eeeff30c1953e8c8e16faddd92e78b.png"},
    "3241660": {"capsule": "https://cdn2.steamgriddb.com/grid/303066e1eee874d633d89ccf8e369567.png"},
    "381840": {
        "cover": "https://cdn2.steamgriddb.com/grid/58032b54074c012eb5e20efeb51b93f5.png",
        "hero": "https://cdn2.steamgriddb.com/hero/4e9e522510b41cda61ce6460b460fec3.jpg",
        "logo": "https://cdn2.steamgriddb.com/logo/65a579da11fa712149bca347ecfcb208.png",
    },
    "3654560": {
        "cover": "https://cdn2.steamgriddb.com/grid/ff4bf2b35971ab9136bf25f3419b9029.png",
        "capsule": "https://cdn2.steamgriddb.com/grid/c1ae7f65d560a6cba5a0f6675e1c320e.png",
        "logo": "https://cdn2.steamgriddb.com/logo/966042b001f36180eac8e8bc2563ad35.png",
    },
    "3768760": {
        "cover": "https://cdn2.steamgriddb.com/grid/9cd0f2a7c17876d6721916f09bce496c.png",
        "capsule": "https://cdn2.steamgriddb.com/grid/500d8e241f646daf35ff245bf885dc3b.png",
        "logo": "https://cdn2.steamgriddb.com/logo/c764eb5714114e3eb470cd04f3873b86.png",
    },
    "3796990": {
        "cover": "https://cdn2.steamgriddb.com/grid/aa33aa6a2cd88547835c1b97ee11b249.png",
        "capsule": "https://cdn2.steamgriddb.com/grid/7066a3df18889c56483516d1a949f311.png",
        "hero": "https://cdn2.steamgriddb.com/hero/309f9c1587ee1d24ef7a40ed71003aad.png",
        "logo": "https://cdn2.steamgriddb.com/logo/69119d4f2670e411071c9cb8d7d01b27.png",
    },
    "4084710": {
        "cover": "https://cdn2.steamgriddb.com/grid/2e3af7de74a212d3499169b9e326109d.png",
        "capsule": "https://cdn2.steamgriddb.com/grid/2ace13134c6340b40fa8fc24c949c584.jpg",
        "hero": "https://cdn2.steamgriddb.com/hero/5552bc53a9d05ca5b28c8b1077d0c3f4.jpg",
        "logo": "https://cdn2.steamgriddb.com/logo/1104d61c6ad1a0f71e795bbf74c9b0ca.png",
    },
    "4150720": {
        "cover": "https://cdn2.steamgriddb.com/grid/09cfd1b4216add661c6527bf49e062bc.png",
        "capsule": "https://cdn2.steamgriddb.com/grid/6d7a30ebd8e19133b0a0da064bf563c2.png",
        "hero": "https://cdn2.steamgriddb.com/hero/41330960426a6e34becad53ed1d49fbf.png",
        "logo": "https://cdn2.steamgriddb.com/logo/1f01d77384514bb195e42952ab4a1ee7.png",
    },
}


def clean_appid(value) -> str:
    raw = str(value if value is not None else "").strip()
    digits = "".join(ch for ch in raw if ch.isdigit())
    return digits if digits and digits != "0" else ""


def steam_art_url(appid, kind: str = "cover") -> str:
    """Direct Steam/SGDB URL for one art slot, identical to the site's steamArtUrl()."""
    aid = clean_appid(appid)
    if not aid:
        return ""
    slot = "logo" if kind == "logotype" else kind
    fallback = SGDB_FALLBACK.get(aid, {}).get(slot)
    if fallback:
        return fallback
    if kind == "cover":
        return f"{STEAM_CDN}/{aid}/library_600x900_2x.jpg"
    if kind == "capsule":
        return f"{STEAM_CDN}/{aid}/capsule_616x353.jpg"
    if kind == "header":
        return f"{STEAM_CDN}/{aid}/header.jpg"
    if kind == "hero":
        return f"{STEAM_CDN}/{aid}/library_hero_2x.jpg"
    if kind in ("logo", "logotype"):
        return f"{STEAM_CDN}/{aid}/logo.png"
    return ""


def steam_art_urls(appid) -> list[str]:
    """Portrait cover (2:3): site cover slot first, then safe Steam variants."""
    aid = clean_appid(appid)
    if not aid:
        return []
    return [
        steam_art_url(aid, "cover"),
        f"{STEAM_CDN}/{aid}/library_600x900.jpg",
        f"{STEAM_CDN}/{aid}/header.jpg",
        f"{CLOUDFLARE_CDN}/{aid}/library_600x900.jpg",
        f"{CLOUDFLARE_CDN}/{aid}/header.jpg",
    ]


def steam_hero_urls(appid) -> list[str]:
    """Wide hero art: site library_hero_2x slot first, then fallbacks."""
    aid = clean_appid(appid)
    if not aid:
        return []
    return [
        steam_art_url(aid, "hero"),
        f"{STEAM_CDN}/{aid}/library_hero.jpg",
        f"{STEAM_CDN}/{aid}/capsule_616x353.jpg",
        f"{STEAM_CDN}/{aid}/header.jpg",
        f"{CLOUDFLARE_CDN}/{aid}/library_hero.jpg",
        f"{CLOUDFLARE_CDN}/{aid}/header.jpg",
    ]


def steam_logo_urls(appid) -> list[str]:
    aid = clean_appid(appid)
    return [steam_art_url(aid, "logo")] if aid else []


def steam_capsule_urls(appid) -> list[str]:
    aid = clean_appid(appid)
    if not aid:
        return []
    return [steam_art_url(aid, "capsule"), steam_art_url(aid, "header")]


def is_media_art(url: str) -> bool:
    value = str(url or "").strip()
    if not value:
        return False
    try:
        return urlparse(value).hostname is not None and urlparse(value).hostname.lower() == MEDIA_HOST
    except ValueError:
        return False


def _abs(base_url: str, url: str) -> str:
    u = str(url or "").strip()
    if not u:
        return ""
    if u.startswith("http://") or u.startswith("https://"):
        return u
    return (base_url or "https://ritrohub.ir").rstrip("/") + "/" + u.lstrip("/")


def card_cover_urls(card, base_url: str = "") -> list[str]:
    """Site cardCover(): media-host main art first, then Steam cover for the app id, then stored cover."""
    direct = str(getattr(card, "cover", "") or "")
    aid = clean_appid(getattr(card, "steam_appid", ""))
    direct_abs = _abs(base_url, direct) if direct else ""
    urls: list[str] = []
    if is_media_art(direct_abs):
        urls.append(direct_abs)
    if aid:
        urls.extend(steam_art_urls(aid))
    if direct_abs and direct_abs not in urls:
        urls.append(direct_abs)
    return [u for u in urls if u]


def card_hero_urls(card, base_url: str = "") -> list[str]:
    """Site cardHero(): direct Steam library_hero for the app id, else stored cover."""
    aid = clean_appid(getattr(card, "steam_appid", ""))
    if aid:
        return steam_hero_urls(aid)
    direct = _abs(base_url, str(getattr(card, "cover", "") or ""))
    return [direct] if direct else []


def card_capsule_urls(card, base_url: str = "") -> list[str]:
    aid = clean_appid(getattr(card, "steam_appid", ""))
    if aid:
        return steam_capsule_urls(aid)
    direct = _abs(base_url, str(getattr(card, "cover", "") or ""))
    return [direct] if direct else []


def card_logo_url(appid) -> str:
    return steam_art_url(appid, "logo")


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
