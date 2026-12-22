"""Syncing the ریت bot's data with a bot host outside Iran (release 103).

The owner wants to run the bot source on a foreign server (Telegram is blocked from the
Iranian one). The bot there has no database, so this endpoint lets it trade data with the
site server on demand:

* the API key lives in ``app_settings`` (only its sha256 digest and an 8-character prefix
  are stored; the owner sees the plain key once when the panel generates it). It is checked
  against ``Authorization: Bearer <key>`` or ``X-Ritro-Sync-Key``;
* ``POST /api/bot/sync`` is one round-trip: the bot pushes its archive posts and its
  Telegram file library, and the server answers with its own archive index, the merged
  Telegram library and the published فارسی‌ساز listings. ``handle_sync`` does the merge and
  the answer; the API module only checks the key and the body shape;
* what the external bot needs in ``.env``: ``RIT_SYNC_URL`` (the full endpoint URL,
  ``https://ritrohub.ir/api/bot/sync``), ``RIT_SYNC_KEY`` (the key from the panel) and
  optionally ``RIT_SYNC_INTERVAL`` (seconds, default 300). The matching client lives in
  ``app.services.rit_bot`` (``sync_with_site``), on the standard library only.

The archive index file is the one ``archive_search`` already keeps, so a synced post is
immediately searchable by both the site's bot and the external one.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.services import archive_search

KEY_HASH = "rit_sync_key_hash"
KEY_PREFIX = "rit_sync_key_prefix"
LAST_SYNC = "rit_sync_last"
BOT_LIBRARY = "rit_bot_library"
KEY_BYTES = 32
KEY_PREFIX_LEN = 8
LIBRARY_LIMIT = 2000
MAX_PUSH_POSTS = 5000
MAX_PUSH_LIBRARY = 2000
LISTING_LIMIT = 500
CONFIG_KEYS = (KEY_HASH, KEY_PREFIX, LAST_SYNC, BOT_LIBRARY)


def _now() -> float:
    return time.time()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_key(raw: str) -> str:
    return hashlib.sha256(str(raw or "").encode("utf-8")).hexdigest()


def new_key() -> str:
    """A 32-byte urlsafe random key; the panel shows it once."""
    return secrets.token_urlsafe(KEY_BYTES)


def _get(db: Session, key: str) -> str:
    from app.models import AppSetting
    row = db.get(AppSetting, key)
    return "" if row is None or row.value is None else str(row.value)


def _put(db: Session, key: str, value: str, *, updated_by: int | None = None) -> None:
    from app.models import AppSetting
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value="", updated_by=updated_by, updated_at=_utc_now())
        db.add(row)
    row.value = value
    if updated_by is not None:
        row.updated_by = updated_by
    row.updated_at = _utc_now()
    db.flush()


# --- key --------------------------------------------------------------------------------

def has_key(db: Session) -> bool:
    return bool(_get(db, KEY_HASH))


def key_prefix(db: Session) -> str:
    return _get(db, KEY_PREFIX)


def generate_key(db: Session, *, updated_by: int | None = None) -> str:
    """Create (or replace) the sync key; only its digest and prefix stay on the server."""
    raw = new_key()
    _put(db, KEY_HASH, hash_key(raw), updated_by=updated_by)
    _put(db, KEY_PREFIX, raw[:KEY_PREFIX_LEN], updated_by=updated_by)
    return raw


def verify(db: Session, raw: str) -> bool:
    """Constant-time check of a presented key against the stored digest."""
    stored = _get(db, KEY_HASH).strip()
    presented = str(raw or "").strip()
    if not stored or not presented:
        return False
    return hmac.compare_digest(hash_key(presented), stored)


def last_sync(db: Session) -> dict:
    text = _get(db, LAST_SYNC).strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def public_state(db: Session, base_url: str = "") -> dict:
    """What the owner panel shows: the endpoint, whether a key exists, its prefix, last sync.

    The key itself is never included here; only ``generate_key``'s response carries it.
    """
    base = str(base_url or "").strip().rstrip("/") or "https://ritrohub.ir"
    return {
        "url": base + "/api/bot/sync",
        "has_key": has_key(db),
        "key_prefix": key_prefix(db),
        "last": last_sync(db),
    }


# --- the Telegram file library kept on the server ---------------------------------------

def _clean_library_item(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    file_id = str(raw.get("file_id") or "").strip()
    if not file_id or len(file_id) > 512:
        return None
    names = []
    for name in raw.get("names") or []:
        value = " ".join(str(name or "").split())[:160]
        if value and value.lower() not in {item.lower() for item in names}:
            names.append(value)
        if len(names) >= 20:
            break
    try:
        added_at = int(raw.get("added_at") or 0)
    except (TypeError, ValueError):
        added_at = 0
    entry = {
        "file_id": file_id,
        "file_name": str(raw.get("file_name") or "")[:200],
        "caption": str(raw.get("caption") or "")[:1000],
        "names": names,
        "chat_id": raw.get("chat_id"),
        "message_id": raw.get("message_id"),
        "kind": str(raw.get("kind") or "")[:120],
        "added_at": added_at,
    }
    return entry


def merge_library(existing, incoming, limit: int = LIBRARY_LIMIT) -> tuple[list[dict], int]:
    """Merge two library lists by ``file_id``; a newer ``added_at`` wins. Returns (items, changed)."""
    by_id: dict[str, dict] = {}
    order: list[str] = []
    for item in existing or []:
        clean = _clean_library_item(item)
        if clean is None:
            continue
        if clean["file_id"] not in by_id:
            order.append(clean["file_id"])
        by_id[clean["file_id"]] = clean
    changed = 0
    for item in incoming or []:
        clean = _clean_library_item(item)
        if clean is None:
            continue
        old = by_id.get(clean["file_id"])
        if old is None:
            order.append(clean["file_id"])
            by_id[clean["file_id"]] = clean
            changed += 1
        elif int(clean.get("added_at") or 0) >= int(old.get("added_at") or 0) and clean != old:
            by_id[clean["file_id"]] = clean
            changed += 1
    items = [by_id[key] for key in order]
    items.sort(key=lambda entry: int(entry.get("added_at") or 0))
    if len(items) > max(1, int(limit)):
        items = items[-max(1, int(limit)):]
    return items, changed


def stored_library(db: Session) -> list[dict]:
    text = _get(db, BOT_LIBRARY).strip()
    if not text:
        return []
    try:
        raw = json.loads(text)
    except ValueError:
        return []
    items = raw.get("items") if isinstance(raw, dict) else raw
    out = []
    for item in items or []:
        clean = _clean_library_item(item)
        if clean is not None:
            out.append(clean)
    return out[:LIBRARY_LIMIT]


def stored_library_updated(db: Session) -> float:
    text = _get(db, BOT_LIBRARY).strip()
    if not text:
        return 0.0
    try:
        raw = json.loads(text)
    except ValueError:
        return 0.0
    if isinstance(raw, dict):
        try:
            return float(raw.get("updated_at") or 0.0)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def save_library(db: Session, items: list[dict], *, updated_at: float | None = None,
                 updated_by: int | None = None) -> None:
    payload = {"version": 1, "updated_at": float(updated_at if updated_at is not None else _now()),
               "items": list(items or [])[:LIBRARY_LIMIT]}
    _put(db, BOT_LIBRARY, json.dumps(payload, ensure_ascii=False), updated_by=updated_by)


# --- published listings for the bot host -------------------------------------------------

def listing_rows(db: Session, limit: int = LISTING_LIMIT) -> list[dict]:
    """Published فارسی‌ساز listings in the small shape the bot's search needs."""
    if db is None:
        return []
    try:
        from app.services import rit_bot
        rows = rit_bot.localization_rows(db, min(int(limit or LISTING_LIMIT), rit_bot.SEARCH_WINDOW))
        games = rit_bot._game_titles(db, rows)
    except Exception:
        return []
    out: list[dict] = []
    for row in rows:
        listing_id = int(getattr(row, "id", 0) or 0)
        try:
            hit = rit_bot.hit_payload(row, games.get(listing_id, ""))
        except Exception:
            continue
        hit["tags"] = [str(tag) for tag in (getattr(row, "tags", None) or []) if str(tag).strip()]
        hit["kind"] = str(getattr(row, "kind", "") or "localization")
        out.append(hit)
    return out


# --- the round-trip ---------------------------------------------------------------------

def handle_sync(db: Session, payload, *, now: float | None = None, remote: str = "") -> dict:
    """One sync round-trip: merge what the bot pushed, answer with what the site holds.

    ``payload``: ``{"bot": "rit", "since": 0, "archive": [post, …], "library": [item, …]}``.
    Every part is optional, so a bot that only wants to pull can send ``{}``.
    """
    payload = payload if isinstance(payload, dict) else {}
    stamp = float(_now() if now is None else now)

    archive_in = payload.get("archive")
    if isinstance(archive_in, dict):
        archive_in = archive_in.get("posts") or []
    if not isinstance(archive_in, list):
        archive_in = []
    archive_in = [post for post in archive_in[:MAX_PUSH_POSTS] if isinstance(post, dict)]
    archive_in_count = 0
    if archive_in:
        index = archive_search.load_index()
        archive_in_count = archive_search.index_merge_posts(index, archive_in)
        index["updated_at"] = max(float(index.get("updated_at") or 0.0), stamp)
        archive_search.save_index(index)

    library_in = payload.get("library")
    if isinstance(library_in, dict):
        library_in = library_in.get("items") or []
    if not isinstance(library_in, list):
        library_in = []
    library_in = [item for item in library_in[:MAX_PUSH_LIBRARY] if isinstance(item, dict)]
    library = stored_library(db)
    library_updated = stored_library_updated(db)
    library_changed = 0
    if library_in:
        library, library_changed = merge_library(library, library_in)
        if library_changed:
            library_updated = stamp
            save_library(db, library, updated_at=library_updated)

    index = archive_search.load_index()
    archive_posts = archive_search.index_posts(index)
    listings = listing_rows(db)
    stats = {
        "archive_in": archive_in_count,
        "archive_out": len(archive_posts),
        "library_in": library_changed,
        "library_out": len(library),
        "listings": len(listings),
    }
    _put(db, LAST_SYNC, json.dumps({
        "at": stamp,
        "remote": str(remote or "")[:80],
        "bot": str(payload.get("bot") or "rit")[:40],
        **stats,
    }, ensure_ascii=False))
    return {
        "ok": True,
        "server_time": stamp,
        "archive": {
            "version": int(index.get("version") or archive_search.INDEX_VERSION),
            "updated_at": float(index.get("updated_at") or 0.0),
            "channels": index.get("channels") or {},
        },
        "library": {"updated_at": library_updated, "items": library},
        "listings": listings,
        "stats": stats,
    }
