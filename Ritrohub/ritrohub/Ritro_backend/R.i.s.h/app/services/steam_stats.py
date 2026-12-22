"""Steam Web API library stats for a linked Steam account (release 101).

The public profile shows three numbers for an account that linked Steam through OpenID:

* ``games_count`` — how many games the Steam account owns (GetOwnedGames);
* ``playtime_hours`` — total playtime across those games, from Steam's own
  ``playtime_forever`` minutes (never the launcher's local counter);
* ``achievements`` — achieved achievements summed over the owned games that track
  community-visible stats (GetPlayerAchievements), newest first by playtime and capped
  at ``ACHIEVEMENT_GAME_LIMIT`` games so one profile view never fans out without a bound.

Steam has no single "total achievements" endpoint, so the sum is per game. A Steam
profile that is private answers GetOwnedGames with an empty ``response`` object; that is
reported as ``status: "private"`` (nothing guessed, no error). A missing API key, an
invalid SteamID64 or a network/API failure is ``status: "unavailable"``.

Everything is standard library only (``urllib``, ``json``, ``concurrent.futures``) and
the HTTP call is injectable (``get``), so the parsing, the cache and the private /
unavailable paths are tested without network. Results are cached in memory per
SteamID64: six hours for a good answer, one hour for a private profile, five minutes for
a failure (so a transient Steam hiccup retries soon and a private profile is not probed
on every page view).
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

OWNED_GAMES_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
PLAYER_ACHIEVEMENTS_URL = "https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"
STEAM_ID_RE = re.compile(r"^7656119\d{10}$")

CACHE_SECONDS = 6 * 3600
PRIVATE_CACHE_SECONDS = 3600
ERROR_CACHE_SECONDS = 300
ACHIEVEMENT_GAME_LIMIT = 25
ACHIEVEMENT_WORKERS = 8
HTTP_TIMEOUT = 6
MAX_BYTES = 2 * 1024 * 1024

STATUS_OK = "ok"
STATUS_PRIVATE = "private"
STATUS_UNAVAILABLE = "unavailable"

# Persian wording the profile page falls back to when it has no translated label.
MESSAGE_PRIVATE_FA = "پروفایل استیم این حساب خصوصیه؛ آمار بازی‌ها و اچیومنت‌ها در دسترس نیست"
MESSAGE_UNAVAILABLE_FA = "آمار استیم الان در دسترس نیست"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow a redirect off the API host
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def default_get(url: str, timeout: float = HTTP_TIMEOUT) -> bytes:
    """One GET against the Steam Web API; https only, no redirects, capped body."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "").lower() != "api.steampowered.com":
        raise ValueError("unexpected host")
    req = urllib.request.Request(url, headers={
        "Accept": "application/json", "User-Agent": "Ritro/0.101"})
    try:
        with _opener.open(req, timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError):
        raise SteamStatsError("network") from None
    if len(data) > MAX_BYTES:
        raise SteamStatsError("response_too_large")
    return data


class SteamStatsError(Exception):
    """A short machine code for any failed Steam Web API read."""


def _unavailable() -> dict:
    return {"status": STATUS_UNAVAILABLE, "games_count": None, "playtime_minutes": None,
            "playtime_hours": None, "achievements": None}


def _private() -> dict:
    return {"status": STATUS_PRIVATE, "games_count": None, "playtime_minutes": None,
            "playtime_hours": None, "achievements": None}


def playtime_hours(minutes) -> float:
    """Minutes → hours, one decimal at most (0 stays 0)."""
    value = max(0, int(minutes or 0))
    return round(value / 60.0, 1)


def parse_owned_games(payload) -> dict:
    """Read one GetOwnedGames reply.

    ``status`` is ``ok`` with the counts, ``private`` when Steam sends an empty
    ``response`` object (a private profile), or ``unavailable`` for anything unexpected.
    """
    if not isinstance(payload, dict):
        return _unavailable()
    response = payload.get("response")
    if not isinstance(response, dict):
        return _unavailable()
    games = response.get("games")
    has_count = "game_count" in response and response.get("game_count") is not None
    if not has_count and not games:
        # Steam answers a private (or hidden) profile with {"response": {}}.
        return _private()
    rows = games if isinstance(games, list) else []
    try:
        count = int(response.get("game_count")) if has_count else len(rows)
    except (TypeError, ValueError):
        count = len(rows)
    count = max(0, count)
    total_minutes = 0
    trackable: list[tuple[int, int]] = []
    for game in rows:
        if not isinstance(game, dict):
            continue
        try:
            minutes = max(0, int(game.get("playtime_forever") or 0))
        except (TypeError, ValueError):
            minutes = 0
        total_minutes += minutes
        appid = game.get("appid")
        if (isinstance(appid, int) and not isinstance(appid, bool) and appid > 0
                and bool(game.get("has_community_visible_stats"))):
            trackable.append((minutes, appid))
    trackable.sort(key=lambda pair: (-pair[0], pair[1]))
    return {
        "status": STATUS_OK,
        "games_count": count,
        "playtime_minutes": total_minutes,
        "playtime_hours": playtime_hours(total_minutes),
        "appids": [appid for _minutes, appid in trackable],
    }


def count_achievements(payload) -> int | None:
    """Achieved achievements in one GetPlayerAchievements reply, or None when not tracked."""
    if not isinstance(payload, dict):
        return None
    stats = payload.get("playerstats")
    if not isinstance(stats, dict):
        return None
    if stats.get("success") not in (1, True, "1", "true"):
        return None
    achievements = stats.get("achievements")
    if not isinstance(achievements, list):
        return None
    achieved = 0
    for item in achievements:
        if not isinstance(item, dict):
            continue
        try:
            if int(item.get("achieved") or 0) == 1:
                achieved += 1
        except (TypeError, ValueError):
            continue
    return achieved


def _json_get(fetch, url: str):
    try:
        raw = fetch(url)
    except Exception:                                    # noqa: BLE001 - every failure is "no answer"
        return None
    try:
        return json.loads(raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw)
    except (ValueError, TypeError, AttributeError):
        return None


def owned_games_url(steam_id: str, api_key: str) -> str:
    query = urllib.parse.urlencode({
        "key": api_key,
        "steamid": steam_id,
        "include_appinfo": 0,
        "include_played_free_games": 1,
        "format": "json",
    })
    return OWNED_GAMES_URL + "?" + query


def achievements_url(appid: int, steam_id: str, api_key: str) -> str:
    query = urllib.parse.urlencode({
        "appid": int(appid),
        "key": api_key,
        "steamid": steam_id,
        "l": "english",
        "format": "json",
    })
    return PLAYER_ACHIEVEMENTS_URL + "?" + query


def fetch_achievements(appid: int, steam_id: str, api_key: str, *, get=None) -> int | None:
    fetch = get or default_get
    return count_achievements(_json_get(fetch, achievements_url(appid, steam_id, api_key)))


def fetch_stats(steam_id: str, api_key: str, *, get=None,
                achievement_limit: int = ACHIEVEMENT_GAME_LIMIT) -> dict:
    """Read a Steam account's public library stats once (no cache)."""
    steam_id = str(steam_id or "").strip()
    if not api_key or not STEAM_ID_RE.fullmatch(steam_id):
        return _unavailable()
    fetch = get or default_get
    parsed = parse_owned_games(_json_get(fetch, owned_games_url(steam_id, api_key)))
    if parsed["status"] != STATUS_OK:
        return {key: value for key, value in parsed.items() if key != "appids"}
    appids = list(parsed.get("appids") or [])
    checked = appids[: max(0, int(achievement_limit))]
    total: int | None = None
    if checked:
        try:
            with ThreadPoolExecutor(max_workers=min(ACHIEVEMENT_WORKERS, len(checked))) as pool:
                results = list(pool.map(
                    lambda appid: fetch_achievements(appid, steam_id, api_key, get=fetch), checked))
        except Exception:                                # noqa: BLE001 - never fail the profile
            results = []
        counts = [value for value in results if value is not None]
        if counts:
            total = int(sum(counts))
    else:
        # Owned games exist but none tracks community-visible stats: zero achieved.
        total = 0
    result = {
        "status": STATUS_OK,
        "games_count": int(parsed["games_count"]),
        "playtime_minutes": int(parsed["playtime_minutes"]),
        "playtime_hours": float(parsed["playtime_hours"]),
        "achievements": total,
    }
    if total is not None and len(appids) > len(checked):
        result["achievements_partial"] = True
    return result


# --- in-memory cache ---------------------------------------------------------------

_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def reset_cache() -> None:
    """Forget every cached Steam account (tests)."""
    with _cache_lock:
        _cache.clear()


def cache_seconds(status: str) -> int:
    if status == STATUS_OK:
        return CACHE_SECONDS
    if status == STATUS_PRIVATE:
        return PRIVATE_CACHE_SECONDS
    return ERROR_CACHE_SECONDS


def linked_stats(steam_id: str, api_key: str, *, get=None, now: float | None = None,
                 use_cache: bool = True, achievement_limit: int = ACHIEVEMENT_GAME_LIMIT) -> dict:
    """Public stats of a linked Steam account, cached in memory per SteamID64."""
    steam_id = str(steam_id or "").strip()
    if not steam_id:
        return {"status": "not_linked", "games_count": None, "playtime_minutes": None,
                "playtime_hours": None, "achievements": None}
    if not STEAM_ID_RE.fullmatch(steam_id):
        return _unavailable()
    if not api_key:
        return _unavailable()
    stamp = time.time() if now is None else float(now)
    if use_cache:
        with _cache_lock:
            hit = _cache.get(steam_id)
        if hit and stamp < hit[0]:
            return dict(hit[1])
    result = fetch_stats(steam_id, api_key, get=get, achievement_limit=achievement_limit)
    expires = stamp + cache_seconds(result["status"])
    with _cache_lock:
        _cache[steam_id] = (expires, dict(result))
    return dict(result)


def linked_block(steam_id: str | None, api_key: str, *, persona: str = "",
                 profile_url: str = "", **kwargs) -> dict:
    """The public member API's ``steam`` block (never raises)."""
    if not steam_id:
        return {"linked": False, "persona": "", "profile_url": "", "stats": None}
    try:
        stats = linked_stats(steam_id, api_key, **kwargs)
    except Exception:                                    # noqa: BLE001 - a profile never 500s
        stats = _unavailable()
    return {"linked": True, "persona": str(persona or ""),
            "profile_url": str(profile_url or ""), "stats": stats}
