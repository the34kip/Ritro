"""Public achievement art and game achievement definitions (release 108).

The site never hotlinks Steam's icon CDN from the browser (blocked for Iranian
visitors and kept out of page markup): the browser asks this router for
``/api/achievements/icon/<appid>/<hash>`` and the API fetches the small JPEG once,
keeps it in a bounded in-memory cache and serves it with a long cache header.

``/api/achievements/game/<appid>`` returns a game's achievement definitions in the
Achievement Watcher Next (AWNext) schema shape: ``name``, ``displayName``,
``description``, ``hidden``, ``icon`` and ``icongray`` (relative icon paths are
rewritten to our own icon route). It is cached in memory for a day. AWNext
(https://github.com/Shirowwww/Achievement-Watcher-Next, LGPL-3.0) is used as the
reference for the definition fields and the icon list layout; its NOTICE is kept
in the repository (Launcher/LICENSES/AWNext-NOTICE.txt).
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
import urllib.request

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

router = APIRouter(prefix="/api/achievements", tags=["achievements"])

_ICON_HOSTS = (
    "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{hash}.jpg",
    "https://community.fastly.steamstatic.com/economy/image/{hash}/64fx64f",
    "https://community.cloudflare.steamstatic.com/economy/image/{hash}/64fx64f",
    "https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/{appid}/{hash}.jpg",
    "https://wsrv.nl/?url=c{iurl}%2Fsteamcommunity%2Fpublic%2Fimages%2Fapps%2F{appid}%2F{hash}.jpg&w=64&h=64&output=jpg",
)
_IURL = "dn.cloudflare.steamstatic.com"
_SCHEMA_URL = "https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/"
_STATS_PAGE = "https://steamcommunity.com/stats/{appid}/achievements/?l=english"
_ICON_TTL = 7 * 24 * 3600
_SCHEMA_TTL = 24 * 3600
_ICON_MAX = 600
_LOCK = threading.Lock()
_ICON_CACHE: dict[str, tuple[bytes, str, float]] = {}
_SCHEMA_CACHE: dict[int, tuple[dict, float]] = {}


def _clean_int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 < number < 10_000_000 else None


def _clean_hash(value: str) -> str:
    text = (value or "").strip()
    if not text or len(text) > 80:
        return ""
    if any(ch not in "0123456789abcdefABCDEF" for ch in text):
        return ""
    return text


def _http_get(url: str, timeout: float = 8.0) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; RitroHub/1.0)",
        "Accept": "image/jpeg,image/png,image/*;q=0.8,text/html;q=0.9,*/*;q=0.5",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed hosts
        body = resp.read(512 * 1024)
        ctype = resp.headers.get("Content-Type", "") or ""
    return body, ctype


def fetch_icon(appid: int, icon_hash: str) -> tuple[bytes, str]:
    """Bytes + content type for one achievement icon from the bounded cache/Steam."""
    key = f"{appid}/{icon_hash}"
    now = time.time()
    with _LOCK:
        hit = _ICON_CACHE.get(key)
        if hit and now - hit[2] < _ICON_TTL:
            return hit[0], hit[1]
    for template in _ICON_HOSTS:
        url = template.format(appid=appid, hash=icon_hash, iurl=_IURL)
        try:
            body, ctype = _http_get(url)
        except Exception:
            continue
        if not body or len(body) < 100:
            continue
        if not ctype.startswith("image/"):
            ctype = "image/jpeg"
        with _LOCK:
            if len(_ICON_CACHE) >= _ICON_MAX:
                for old_key in sorted(_ICON_CACHE, key=lambda k: _ICON_CACHE[k][2])[: max(1, _ICON_MAX // 4)]:
                    _ICON_CACHE.pop(old_key, None)
            _ICON_CACHE[key] = (body, ctype, now)
        return body, ctype
    raise HTTPException(status_code=404, detail="آیکون اچیومنت پیدا نشد")


@router.get("/icon/{appid}/{icon_hash}")
def achievement_icon(appid: str, icon_hash: str):
    appid_clean = _clean_int(appid)
    hash_clean = _clean_hash(icon_hash)
    if appid_clean is None or not hash_clean:
        raise HTTPException(status_code=404, detail="آیکون اچیومنت پیدا نشد")
    body, ctype = fetch_icon(appid_clean, hash_clean)
    return Response(content=body, media_type=ctype, headers={
        "Cache-Control": "public, max-age=604800, immutable",
        "X-Content-Type-Options": "nosniff",
    })


def _icon_path(appid: int, icon_hash: str) -> str:
    hash_clean = _clean_hash(icon_hash)
    if not hash_clean:
        return ""
    return f"/api/achievements/icon/{appid}/{hash_clean}"


def _schema_definitions(appid: int, payload) -> dict:
    game = payload.get("game") if isinstance(payload, dict) else None
    stats = game.get("availableGameStats") if isinstance(game, dict) else None
    items = stats.get("achievements") if isinstance(stats, dict) else None
    out: list[dict] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:191]
        if not name:
            continue
        icon = str(item.get("icon") or "").strip()
        icongray = str(item.get("icongray") or "").strip()
        icon_hash = ""
        if icon:
            icon_hash = icon.rsplit("/", 1)[-1]
            if icon_hash.lower().endswith(".jpg"):
                icon_hash = icon_hash[:-4]
        gray_hash = ""
        if icongray:
            gray_hash = icongray.rsplit("/", 1)[-1]
            if gray_hash.lower().endswith(".jpg"):
                gray_hash = gray_hash[:-4]
        out.append({
            "name": name,
            "displayName": str(item.get("displayName") or name)[:200],
            "description": str(item.get("description") or item.get("desc") or "")[:400],
            "hidden": bool(item.get("hidden")),
            "icon": _icon_path(appid, icon_hash) or icon,
            "icongray": _icon_path(appid, gray_hash) or icongray,
        })
    return {"appid": appid, "total": len(out), "achievements": out}


_TAG_RE = re.compile(r"<[^>]+>")
_TITLE_RE = re.compile(r'class="[^"]*achieveTxt[^"]*"[^>]*>(.*?)</div>', re.S | re.I)
_DESC_RE = re.compile(r'class="[^"]*achieveDesc[^"]*"[^>]*>(.*?)</div>', re.S | re.I)


def _strip_html(value: str) -> str:
    import html as _html
    return _html.unescape(_TAG_RE.sub(" ", value or "")).strip()


def _community_definitions(appid: int, page: str) -> dict:
    """Definitions parsed from Steam's public community stats page (no API key)."""
    out: list[dict] = []
    seen: set[str] = set()
    pattern = re.compile(r'<img[^>]+src="[^"]*(?:/apps/' + str(appid) + r'/|/economy/image/)([0-9a-fA-F]{8,64})(?:\.jpg|/)')
    for match in pattern.finditer(page or ""):
        h = match.group(1)
        if h in seen:
            continue
        seen.add(h)
        window = page[match.start(): match.start() + 2600]
        title_m = _TITLE_RE.search(window)
        desc_m = _DESC_RE.search(window)
        name = _strip_html(title_m.group(1)) if title_m else ""
        desc = _strip_html(desc_m.group(1)) if desc_m else ""
        if not name:
            continue
        out.append({
            "name": f"ach_{h[:12]}",
            "displayName": name[:200],
            "description": desc[:400],
            "hidden": False,
            "icon": _icon_path(appid, h),
            "icongray": "",
        })
    return {"appid": appid, "total": len(out), "achievements": out}


def fetch_game_definitions(appid: int) -> dict:
    now = time.time()
    with _LOCK:
        hit = _SCHEMA_CACHE.get(appid)
        if hit and now - hit[1] < _SCHEMA_TTL:
            return hit[0]
    key = ""
    try:
        from app.core.config import settings
        key = str(getattr(settings, "steam_api_key", "") or "")
    except Exception:
        key = ""
    params = {"appid": appid, "l": "english"}
    if key:
        params["key"] = key
    url = _SCHEMA_URL + "?" + urllib.parse.urlencode(params)
    payload: dict = {}
    try:
        body, _ = _http_get(url, timeout=8.0)
        payload = json.loads(body.decode("utf-8", "replace"))
    except Exception:
        payload = {}
    data = _schema_definitions(appid, payload)
    if not data["achievements"]:
        try:
            body, _ = _http_get(_STATS_PAGE.format(appid=appid), timeout=8.0)
            data = _community_definitions(appid, body.decode("utf-8", "replace"))
        except Exception:
            pass
    data["available"] = bool(data["achievements"])
    with _LOCK:
        _SCHEMA_CACHE[appid] = (data, now)
    return data


@router.get("/game/{appid}")
def game_achievements(appid: str):
    appid_clean = _clean_int(appid)
    if appid_clean is None:
        raise HTTPException(status_code=404, detail="این بازی پیدا نشد")
    return fetch_game_definitions(appid_clean)
