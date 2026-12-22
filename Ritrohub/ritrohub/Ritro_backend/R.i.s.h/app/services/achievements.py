"""User achievements pushed by the RitroHub launcher (release 105).

The launcher reads the local emulator files and Achievement Watcher's cache, then pushes
only identifiers: ``appid``, ``api_name``, unlock state/time, game title and the Steam
icon hash when the local file has one. No image is ever uploaded or stored here — the
frontend builds the Steam CDN address from appid + hash itself.

Pure helpers (`normalize_rows`, `summarize`, `icon_url`) are stdlib-only and covered
by `tests/test_r105_achievements_pure.py` without a database.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone

from sqlalchemy.orm import Session

MAX_BATCH = 5000
MAX_SCHEMA_LOOKUPS = 5
ICON_HASH_RE = re.compile(r"^[0-9a-fA-F]{1,80}$")
API_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,191}$")
ICON_CDN = ("https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/"
           "{appid}/{icon_hash}.jpg")
# Achievement Watcher Next metadata keys that the launcher sometimes sends as rows;
# they are not achievement API names and must never be stored (lower-cased for lookup).
JUNK_API_NAMES = frozenset({
    "checkedat", "fetchedat", "count", "gameid", "version", "achieved",
    "curprogress", "maxprogress", "unlocktime", "miss", "cpu", "platinum", "trophies",
})
SCHEMA_URL = "https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/"


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def clean_appid(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 < number < 10_000_000 else None


def clean_api_name(value) -> str:
    text = str(value or "").strip()
    if not text or not API_NAME_RE.match(text):
        return ""
    return text[:191]


def clean_icon_hash(value) -> str:
    text = str(value or "").strip()
    if not text or not ICON_HASH_RE.match(text):
        return ""
    return text


def clean_title(value) -> str:
    text = " ".join(str(value or "").split())
    return text[:200]


def parse_unlocked_at(value) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return _as_utc(value)
    if isinstance(value, (int, float)):
        try:
            stamp = float(value)
            if stamp > 10_000_000_000:  # milliseconds
                stamp /= 1000.0
            return datetime.fromtimestamp(stamp, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return parse_unlocked_at(int(text))
    try:
        return _as_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))
    except ValueError:
        return None


def normalize_rows(rows) -> list[dict]:
    """Clean, validate and dedupe a batch by (appid, api_name).

    A duplicate inside one batch keeps the last title/icon/unlock time, but an unlocked
    flag is never lost: true wins over false. Invalid appids and empty names are dropped.
    """
    by_key: dict[tuple[int, str], dict] = {}
    for raw in rows or []:
        if not isinstance(raw, dict):
            continue
        appid = clean_appid(raw.get("appid"))
        api_name = clean_api_name(raw.get("api_name") or raw.get("name") or raw.get("apiname"))
        if appid is None or not api_name:
            continue
        if api_name.lower() in JUNK_API_NAMES:
            continue
        key = (appid, api_name)
        unlocked = bool(raw.get("unlocked", raw.get("earned", False)))
        item = {
            "appid": appid,
            "api_name": api_name,
            "unlocked": unlocked,
            "unlocked_at": parse_unlocked_at(raw.get("unlocked_at") or raw.get("earned_time")),
            "game_title": clean_title(raw.get("game_title") or raw.get("title")),
            "icon_hash": clean_icon_hash(raw.get("icon_hash") or raw.get("icon")),
        }
        previous = by_key.get(key)
        if previous is not None:
            if previous["unlocked"] and not item["unlocked"]:
                item["unlocked"] = True
                item["unlocked_at"] = previous["unlocked_at"] or item["unlocked_at"]
            elif item["unlocked"] and previous["unlocked"]:
                times = [t for t in (previous["unlocked_at"], item["unlocked_at"]) if t is not None]
                item["unlocked_at"] = min(times) if times else None
            if not item["game_title"]:
                item["game_title"] = previous["game_title"]
            if not item["icon_hash"]:
                item["icon_hash"] = previous["icon_hash"]
        by_key[key] = item
    return sorted(by_key.values(), key=lambda row: (row["appid"], row["api_name"]))


def schema_icon_hashes(payload) -> dict[str, str]:
    """api_name -> icon hash from a GetSchemaForGame reply (pure).

    Steam's schema lists every achievement of a game with its icon hash; only the hash
    is kept so the frontend builds the CDN URL and no image touches this server.
    """
    if not isinstance(payload, dict):
        return {}
    game = payload.get("game")
    stats = game.get("availableGameStats") if isinstance(game, dict) else None
    achievements = stats.get("achievements") if isinstance(stats, dict) else None
    out: dict[str, str] = {}
    if not isinstance(achievements, list):
        return out
    for item in achievements:
        if not isinstance(item, dict):
            continue
        api_name = clean_api_name(item.get("name"))
        icon = clean_icon_hash(item.get("icon"))
        if api_name and icon and api_name not in out:
            out[api_name] = icon
    return out


def _steam_api_key() -> str:
    try:
        from app.core.config import settings
        return str(getattr(settings, "steam_api_key", "") or "")
    except Exception:
        return ""


def fetch_schema_icon_hashes(appid: int, *, get=None, api_key: str | None = None) -> dict[str, str]:
    """Steam GetSchemaForGame icon hashes for one app; ``{}`` on any failure (never raises)."""
    appid_clean = clean_appid(appid)
    if appid_clean is None:
        return {}
    key = _steam_api_key() if api_key is None else str(api_key or "")
    params = {"appid": appid_clean, "l": "english"}
    if key:
        params["key"] = key
    url = SCHEMA_URL + "?" + urllib.parse.urlencode(params)
    if get is None:
        try:
            from app.services import steam_import
            raw = steam_import.http_get(url, timeout=8)
        except Exception:
            return {}
    else:
        try:
            raw = get(url)
        except Exception:
            return {}
    if not raw:
        return {}
    try:
        payload = json.loads(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw))
    except (ValueError, UnicodeDecodeError):
        return {}
    return schema_icon_hashes(payload)


def apply_schema_icon_hashes(items: list[dict], *, get=None, api_key: str | None = None,
                             limit: int = MAX_SCHEMA_LOOKUPS) -> int:
    """Fill missing `icon_hash` values on normalized item dicts via GetSchemaForGame.

    Only appids that actually have a row without a hash are fetched, at most `limit`
    games per call. Returns how many rows gained a hash.
    """
    missing: dict[int, list[dict]] = {}
    for item in items or []:
        if item.get("icon_hash"):
            continue
        appid = clean_appid(item.get("appid"))
        if appid is not None:
            missing.setdefault(appid, []).append(item)
    filled = 0
    for appid, rows in list(missing.items())[:max(0, int(limit or 0))]:
        hashes = fetch_schema_icon_hashes(appid, get=get, api_key=api_key)
        if not hashes:
            continue
        for row in rows:
            icon = hashes.get(str(row.get("api_name") or ""))
            if icon and not row.get("icon_hash"):
                row["icon_hash"] = icon
                filled += 1
    return filled


def _fill_missing_row_hashes(db: Session, rows, *, get=None, api_key: str | None = None,
                             limit: int = MAX_SCHEMA_LOOKUPS) -> int:
    """Resolve missing hashes on stored rows (best effort) and persist only the hash."""
    missing: dict[int, list] = {}
    for row in rows or []:
        if str(getattr(row, "icon_hash", "") or "").strip():
            continue
        appid = clean_appid(getattr(row, "appid", None))
        if appid is not None:
            missing.setdefault(appid, []).append(row)
    filled = 0
    for appid, group in list(missing.items())[:max(0, int(limit or 0))]:
        hashes = fetch_schema_icon_hashes(appid, get=get, api_key=api_key)
        if not hashes:
            continue
        for row in group:
            icon = hashes.get(str(getattr(row, "api_name", "") or ""))
            if icon and not str(getattr(row, "icon_hash", "") or "").strip():
                row.icon_hash = icon
                filled += 1
    if filled:
        try:
            db.flush()
        except Exception:
            pass
    return filled


def icon_url(appid: int, icon_hash: str) -> str:
    """Steam's own CDN address for an achievement icon, or "" when the hash is unknown."""
    appid_clean = clean_appid(appid)
    hash_clean = clean_icon_hash(icon_hash)
    if appid_clean is None or not hash_clean:
        return ""
    return ICON_CDN.format(appid=appid_clean, icon_hash=hash_clean)


def _row_fields(row) -> dict:
    if isinstance(row, dict):
        return row
    return {
        "appid": int(row.appid),
        "api_name": str(row.api_name),
        "unlocked": bool(row.unlocked),
        "unlocked_at": row.unlocked_at,
        "game_title": str(row.game_title or ""),
        "icon_hash": str(row.icon_hash or ""),
    }


def summarize(rows) -> dict:
    """Group achievement rows per game with completion percent and counts."""
    games: dict[int, dict] = {}
    for raw in rows or []:
        item = _row_fields(raw)
        appid = clean_appid(item.get("appid"))
        api_name = clean_api_name(item.get("api_name"))
        if appid is None or not api_name:
            continue
        game = games.setdefault(appid, {
            "appid": appid,
            "game_title": "",
            "total": 0,
            "unlocked": 0,
            "achievements": [],
        })
        title = clean_title(item.get("game_title"))
        if title and not game["game_title"]:
            game["game_title"] = title
        unlocked = bool(item.get("unlocked"))
        unlocked_at = item.get("unlocked_at")
        if isinstance(unlocked_at, datetime):
            unlocked_at = unlocked_at.isoformat()
        elif unlocked_at is not None:
            parsed = parse_unlocked_at(unlocked_at)
            unlocked_at = parsed.isoformat() if parsed else None
        icon_hash = clean_icon_hash(item.get("icon_hash"))
        game["achievements"].append({
            "api_name": api_name,
            "unlocked": unlocked,
            "unlocked_at": unlocked_at if unlocked else None,
            "icon_hash": icon_hash,
            "icon_url": icon_url(appid, icon_hash),
        })
        game["total"] += 1
        if unlocked:
            game["unlocked"] += 1
    result_games: list[dict] = []
    total_all = 0
    unlocked_all = 0
    for game in games.values():
        total = int(game["total"])
        unlocked = int(game["unlocked"])
        total_all += total
        unlocked_all += unlocked
        game["percent"] = round(unlocked * 100 / total) if total else 0
        game["achievements"].sort(key=lambda item: (not item["unlocked"], item["api_name"].lower()))
        if not game["game_title"]:
            game["game_title"] = f"App {game['appid']}"
        result_games.append(game)
    result_games.sort(key=lambda item: (-item["unlocked"], -item["total"], item["game_title"].lower()))
    return {
        "total": total_all,
        "unlocked": unlocked_all,
        "percent": round(unlocked_all * 100 / total_all) if total_all else 0,
        "games_count": len(result_games),
        "games": result_games,
    }


def upsert_for_user(db: Session, user_id: int, raw_rows, now: datetime | None = None) -> dict:
    """Batch upsert one user's achievements. An unlock is never taken back to locked."""
    from app.models import UserAchievement

    now = _as_utc(now) or datetime.now(timezone.utc)
    rows = normalize_rows(raw_rows)[:MAX_BATCH]
    if not rows:
        return {"received": 0, "added": 0, "updated": 0, "total": 0, "unlocked": 0}
    # Launcher rows sometimes arrive without the icon hash; ask Steam's schema once per
    # game for the missing ones (only the hash is stored, never the image).
    try:
        apply_schema_icon_hashes(rows)
    except Exception:
        pass
    appids = {row["appid"] for row in rows}
    existing = (db.query(UserAchievement)
                  .filter(UserAchievement.user_id == user_id, UserAchievement.appid.in_(appids))
                  .all())
    by_key = {(int(row.appid), row.api_name): row for row in existing}
    added = 0
    updated = 0
    for item in rows:
        key = (item["appid"], item["api_name"])
        row = by_key.get(key)
        if row is None:
            row = UserAchievement(user_id=user_id, appid=item["appid"], api_name=item["api_name"])
            db.add(row)
            by_key[key] = row
            added += 1
            row.unlocked = bool(item["unlocked"])
            row.unlocked_at = item["unlocked_at"] if item["unlocked"] else None
            row.game_title = item["game_title"]
            row.icon_hash = item["icon_hash"]
            row.last_synced = now
            continue
        changed = False
        if item["unlocked"] and not row.unlocked:
            row.unlocked = True
            changed = True
        if row.unlocked:
            times = [t for t in (_as_utc(row.unlocked_at), _as_utc(item["unlocked_at"])) if t is not None]
            new_time = min(times) if times else None
            if new_time is not None and new_time != _as_utc(row.unlocked_at):
                row.unlocked_at = new_time
                changed = True
        elif item["unlocked"] is False and row.unlocked is None:
            row.unlocked = False
        if item["game_title"] and row.game_title != item["game_title"]:
            row.game_title = item["game_title"]
            changed = True
        if item["icon_hash"] and row.icon_hash != item["icon_hash"]:
            row.icon_hash = item["icon_hash"]
            changed = True
        row.last_synced = now
        if changed:
            updated += 1
    db.flush()
    stored = (db.query(UserAchievement).filter(UserAchievement.user_id == user_id).all())
    unlocked_count = sum(1 for row in stored if row.unlocked)
    return {
        "received": len(rows),
        "added": added,
        "updated": updated,
        "total": len(stored),
        "unlocked": unlocked_count,
    }


def for_user(db: Session, user_id: int) -> dict:
    from app.models import UserAchievement
    rows = (db.query(UserAchievement)
              .filter(UserAchievement.user_id == user_id)
              .order_by(UserAchievement.appid.asc(), UserAchievement.api_name.asc())
              .all())
    if any(not str(getattr(row, "icon_hash", "") or "").strip() for row in rows):
        try:
            _fill_missing_row_hashes(db, rows)
        except Exception:
            pass
    return summarize(rows)


def profile_block(db: Session, user_id: int) -> dict:
    """Public-safe achievements summary for /api/members/<public_id>.

    Only the achievement identifiers, counts and Steam icon URLs are exposed; nothing
    private is included and an account with no rows gets an empty block.
    """
    return for_user(db, user_id)
