"""Steam popularity sync and cached Steam profiles (release 79).

The owner's ask: every game whose Steam App ID is known should follow Steam's own
ordering (Steam's most played / top sellers), and the game page should quietly show
Steam facts. This module owns three jobs, all stdlib + existing services, no new
dependency:

1. Read Steam's public popularity lists. Each source is independent and failure
   tolerant: the most-played chart comes from ``api.steampowered.com``'s
   ``ISteamChartsService/GetMostPlayedGames``, and the top-sellers / new-releases
   lists come from ``store.steampowered.com/api/featuredcategories`` (with the store
   search page as a fallback for top sellers). A source that fails adds a Persian
   error line and the other sources still update.
2. One sync pass (``sync_once``): fill ``steam_appid`` for listings whose source links
   point at a Steam ``/app/<id>`` page, write ``steam_rank`` and ``steam_synced_at``
   for every listing with an App ID (rank ascending = Steam's order), and match games
   that still have no App ID through the existing ``steam_import.match_title`` store
   search. Approved listings take a confident match automatically; pending drafts get
   a proposal with its confidence score for an admin to apply.
3. A day-cached Steam profile per App ID (``steam_profiles`` table) for the listing
   page's Steam block: release date, developers, publishers, genres, categories,
   Metacritic and the review summary.

Every network read goes through an injectable ``get(url) -> bytes`` so tests never
touch the network. Nothing here raises to its caller; failures come back as data.
"""
from __future__ import annotations

import json
import logging
import queue
import re
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from app.services import steam_import

log = logging.getLogger("ritro.steam_sync")

MOST_PLAYED_URL = "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"
FEATURED_URL = "https://store.steampowered.com/api/featuredcategories?cc=us&l=english"
TOPSELLERS_SEARCH_URL = (
    "https://store.steampowered.com/search/results/?query&start=0&count=100"
    "&filter=topsellers&cc=us&l=english&infinite=1"
)
REVIEWS_URL = "https://store.steampowered.com/appreviews/{appid}?json=1&language=all&purchase_type=all&num_per_page=0"
APP_RE = re.compile(r"(?:store\.steampowered\.com|steamcommunity\.com)/app/(\d+)", re.IGNORECASE)
APP_PATH_RE = re.compile(r"/app/(\d+)")

SYNC_TIMEOUT_SECONDS = 10
PROFILE_TIMEOUT_SECONDS = 8
MAX_JSON_BYTES = 2 * 1024 * 1024
PROFILE_CACHE_HOURS = 24
MATCH_LIMIT_PER_RUN = 40
MATCH_THRESHOLD = 0.86
MAX_LIST_ITEMS = 100

MESSAGE_MOST_PLAYED = "فهرست پربازی‌شده‌های استیم خوانده نشد."
MESSAGE_FEATURED = "فهرست پرفروش‌ها و تازه‌های استیم خوانده نشد."
MESSAGE_TOPSELLERS = "فهرست پرفروش‌های استیم خوانده نشد."
MESSAGE_PROFILE = "اطلاعات این بازی از استیم خوانده نشد."
MESSAGE_REVIEWS = "خلاصهٔ نظرهای استیم خوانده نشد."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str:
    if not value:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _default_get(url: str, timeout: float = SYNC_TIMEOUT_SECONDS) -> bytes:
    """Read one JSON/HTML URL with a short timeout and a size cap."""
    return steam_import.http_get(url, timeout=timeout)


def _load_json(raw, limit: int = MAX_JSON_BYTES) -> dict | list | None:
    if not raw or len(raw) > limit:
        return None
    try:
        if isinstance(raw, (dict, list)):
            return raw
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return None


def _names(items, limit: int = 20) -> list[str]:
    out: list[str] = []
    for item in items or []:
        if isinstance(item, dict):
            value = str(item.get("description") or "").strip()
        else:
            value = str(item or "").strip()
        if value and value not in out:
            out.append(value)
        if len(out) >= limit:
            break
    return out


def parse_most_played(payload) -> list[dict]:
    """Steam's most-played chart as a list of {appid, rank, concurrent, peak}.

    The endpoint wraps the list in ``response.ranks``; a payload of a different shape
    returns an empty list instead of raising.
    """
    data = payload.get("response") if isinstance(payload, dict) else None
    ranks = data.get("ranks") if isinstance(data, dict) else None
    if not isinstance(ranks, list):
        return []
    out: list[dict] = []
    seen: set[int] = set()
    for item in ranks:
        if not isinstance(item, dict):
            continue
        try:
            appid = int(item.get("appid") or 0)
            rank = int(item.get("rank") or 0)
        except (TypeError, ValueError):
            continue
        if appid <= 0 or rank <= 0 or appid in seen:
            continue
        seen.add(appid)
        out.append({
            "appid": appid,
            "rank": rank,
            "concurrent": int(item.get("concurrent_in_game") or 0),
            "peak": int(item.get("peak_in_game") or 0),
        })
    out.sort(key=lambda row: row["rank"])
    return out[:MAX_LIST_ITEMS]


def parse_featuredcategories(payload) -> dict:
    """Top sellers and new releases from Steam's store featuredcategories answer."""
    out = {"top_sellers": [], "new_releases": []}
    if not isinstance(payload, dict):
        return out
    for key in ("top_sellers", "new_releases"):
        block = payload.get(key)
        items = block.get("items") if isinstance(block, dict) else None
        if not isinstance(items, list):
            continue
        seen: set[int] = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                appid = int(item.get("id") or 0)
            except (TypeError, ValueError):
                continue
            if appid > 0 and appid not in seen:
                seen.add(appid)
                out[key].append(appid)
        out[key] = out[key][:MAX_LIST_ITEMS]
    return out


def parse_topsellers_html(payload) -> list[int]:
    """Parse Steam's topsellers search page/JSON (results_html) for App IDs in order."""
    text = ""
    if isinstance(payload, dict):
        text = str(payload.get("results_html") or "")
    elif isinstance(payload, (bytes, bytearray)):
        text = payload.decode("utf-8", "replace")
    elif isinstance(payload, str):
        text = payload
    seen: set[int] = set()
    out: list[int] = []
    for match in APP_PATH_RE.finditer(text):
        appid = int(match.group(1))
        if appid > 0 and appid not in seen:
            seen.add(appid)
            out.append(appid)
        if len(out) >= MAX_LIST_ITEMS:
            break
    return out


def _fetch_json(url: str, get=None, timeout: float = SYNC_TIMEOUT_SECONDS):
    fetch = get or _default_get
    try:
        raw = fetch(url) if get is not None else fetch(url, timeout)
    except TypeError:
        try:
            raw = fetch(url)
        except Exception:
            return None
    except Exception:
        return None
    return _load_json(raw)


def collect_steam_lists(get=None) -> dict:
    """Read every public Steam list; each source succeeds or fails on its own."""
    sources: list[dict] = []
    errors: list[str] = []
    most_played: list[int] = []
    top_sellers: list[int] = []
    new_releases: list[int] = []

    payload = _fetch_json(MOST_PLAYED_URL, get=get)
    ranks = parse_most_played(payload)
    if ranks:
        most_played = [row["appid"] for row in ranks]
        sources.append({"key": "most_played", "ok": True, "count": len(most_played), "error": ""})
    else:
        sources.append({"key": "most_played", "ok": False, "count": 0, "error": MESSAGE_MOST_PLAYED})
        errors.append(MESSAGE_MOST_PLAYED)

    featured = parse_featuredcategories(_fetch_json(FEATURED_URL, get=get))
    top_sellers = list(featured.get("top_sellers") or [])
    new_releases = list(featured.get("new_releases") or [])
    if top_sellers:
        sources.append({"key": "top_sellers", "ok": True, "count": len(top_sellers), "error": ""})
    if new_releases:
        sources.append({"key": "new_releases", "ok": True, "count": len(new_releases), "error": ""})

    if not top_sellers:
        fallback_payload = _fetch_json(TOPSELLERS_SEARCH_URL, get=get)
        parsed = parse_topsellers_html(fallback_payload)
        if parsed:
            top_sellers = parsed
            sources.append({"key": "top_sellers", "ok": True, "count": len(top_sellers), "error": "", "fallback": True})
        else:
            sources.append({"key": "top_sellers", "ok": False, "count": 0, "error": MESSAGE_TOPSELLERS})
            errors.append(MESSAGE_TOPSELLERS)

    if not new_releases and not any(row["key"] == "new_releases" for row in sources):
        sources.append({"key": "new_releases", "ok": False, "count": 0, "error": MESSAGE_FEATURED})
        errors.append(MESSAGE_FEATURED)

    return {
        "lists": {
            "most_played": most_played,
            "top_sellers": top_sellers,
            "new_releases": new_releases,
        },
        "sources": sources,
        "errors": errors,
    }


def build_rank_map(most_played: list, top_sellers: list) -> dict[int, int]:
    """One ascending Steam rank per App ID from both lists (best position wins).

    A game on either list gets the lower (better) of its positions, so ordering by
    ``steam_rank`` follows Steam's own popularity; games on neither list stay NULL.
    """
    best: dict[int, int] = {}
    for position, appid in enumerate(most_played or [], start=1):
        try:
            value = int(appid)
        except (TypeError, ValueError):
            continue
        if value > 0:
            best[value] = min(best.get(value, position), position)
    for position, appid in enumerate(top_sellers or [], start=1):
        try:
            value = int(appid)
        except (TypeError, ValueError):
            continue
        if value > 0:
            best[value] = min(best.get(value, position), position)
    return best


def appid_from_links(urls) -> int | None:
    """First Steam App ID found in a list of links (store /app/, steamcommunity /app/)."""
    for raw in urls or []:
        text = str(raw or "").strip()
        if not text:
            continue
        match = APP_RE.search(text) or APP_PATH_RE.search(text)
        if match:
            value = int(match.group(1))
            if 0 < value <= 2_147_483_647:
                return value
        parsed = steam_import.parse_appid(text)
        if parsed:
            return parsed
    return None


def _registry_source_links(db) -> dict[int, list[str]]:
    """Listing id -> its registry source URLs (one query for the whole run)."""
    from app.models import ListingSource, SourceSite
    out: dict[int, list[str]] = {}
    try:
        rows = (db.query(ListingSource.listing_id, SourceSite.url)
                  .join(SourceSite, SourceSite.id == ListingSource.source_id)
                  .all())
    except Exception:
        return out
    for listing_id, url in rows:
        if url:
            out.setdefault(int(listing_id), []).append(str(url))
    return out


def _row_links(row: DownloadListing, registry_links: list[str]) -> list[str]:
    links: list[str] = []
    if row.source_site_url:
        links.append(str(row.source_site_url))
    for part in (row.download_parts or []):
        if isinstance(part, dict) and part.get("url"):
            links.append(str(part["url"]))
    links.extend(registry_links or [])
    return links


def fill_appids_from_links(db, *, get=None) -> int:
    """Fill ``steam_appid`` where a source/download link points at a Steam app page.

    Only listings that still have no App ID are touched. Returns how many were linked.
    """
    from app.models import DownloadListing
    registry_links = _registry_source_links(db)
    rows = (db.query(DownloadListing)
              .filter(DownloadListing.steam_appid.is_(None))
              .all())
    filled = 0
    for row in rows:
        appid = appid_from_links(_row_links(row, registry_links.get(row.id, [])))
        if not appid:
            continue
        row.steam_appid = int(appid)
        row.steam_match_score = 1.0
        row.steam_match = {"appid": int(appid), "name": row.title, "score": 1.0,
                           "status": "link", "at": _iso(_now())}
        filled += 1
    return filled


def match_missing(db, *, get=None, limit: int = MATCH_LIMIT_PER_RUN,
                  threshold: float = MATCH_THRESHOLD) -> dict:
    """Find Steam App IDs for games without one through the store title search.

    Approved games take a confident match right away (``status`` auto). Pending drafts
    only get the proposal stored in ``steam_match`` (``status`` proposed) so an admin
    decides. Returns the matched list and the proposals with their confidence.
    """
    from app.models import DownloadListing
    fetch = get or _default_get
    rows = (db.query(DownloadListing)
              .filter(DownloadListing.steam_appid.is_(None),
                      DownloadListing.kind.in_(("game", "featured")),
                      DownloadListing.status.in_(("approved", "pending")))
              .order_by(DownloadListing.id.asc())
              .limit(max(0, int(limit)))
              .all())
    matched: list[dict] = []
    proposals: list[dict] = []
    for row in rows:
        title = str(row.title or "").strip()
        if len(title) < 2:
            continue
        try:
            result = steam_import.match_title(title, get=fetch, threshold=threshold)
        except Exception:
            result = {}
        appid = int(result.get("appid") or 0) if isinstance(result, dict) else 0
        if not appid:
            continue
        score = float(result.get("score") or 0)
        name = str(result.get("name") or "")
        record = {"id": row.id, "title": row.title, "appid": appid, "name": name,
                  "score": round(score, 3), "status": "auto" if row.status == "approved" else "proposed"}
        row.steam_match_score = round(score, 3)
        row.steam_match = {"appid": appid, "name": name, "score": round(score, 3),
                           "status": record["status"], "at": _iso(_now())}
        if row.status == "approved":
            row.steam_appid = appid
            matched.append(record)
        else:
            proposals.append(record)
    return {"matched": matched, "proposals": proposals}


def sync_once(db, *, get=None, actor_id: int | None = None,
              do_match: bool = True, match_limit: int = MATCH_LIMIT_PER_RUN) -> dict:
    """One full sync pass; returns and stores the run payload.

    Never raises for a source failure: the lists that loaded still update the ranks,
    and the errors are reported in Persian.
    """
    from app.models import DownloadListing, SteamSyncRun
    started = _now()
    clock = time.monotonic()
    collected = collect_steam_lists(get=get)
    lists = collected["lists"]
    rank_map = build_rank_map(lists.get("most_played") or [], lists.get("top_sellers") or [])

    linked_from_links = fill_appids_from_links(db, get=get)
    db.flush()

    now = _now()
    ranked = 0
    cleared = 0
    appid_count = 0
    rows = (db.query(DownloadListing).filter(DownloadListing.steam_appid.isnot(None)).all())
    for row in rows:
        try:
            appid = int(row.steam_appid)
        except (TypeError, ValueError):
            continue
        appid_count += 1
        rank = rank_map.get(appid)
        if rank is None:
            if row.steam_rank is not None:
                cleared += 1
            row.steam_rank = None
        else:
            row.steam_rank = int(rank)
            ranked += 1
        row.steam_synced_at = now

    matched: list[dict] = []
    proposals: list[dict] = []
    if do_match:
        match_result = match_missing(db, get=get, limit=match_limit)
        matched = match_result.get("matched") or []
        proposals = match_result.get("proposals") or []

    db.flush()
    finished = _now()
    payload = {
        "started_at": _iso(started),
        "finished_at": _iso(finished),
        "duration_ms": int((time.monotonic() - clock) * 1000),
        "sources": collected["sources"],
        "errors": collected["errors"],
        "lists": lists,
        "ranks": {str(appid): rank for appid, rank in list(rank_map.items())[:400]},
        "counts": {
            "linked_from_links": linked_from_links,
            "listings_with_appid": appid_count,
            "ranked": ranked,
            "cleared": cleared,
            "matched": len(matched),
            "proposed": len(proposals),
            "most_played": len(lists.get("most_played") or []),
            "top_sellers": len(lists.get("top_sellers") or []),
            "new_releases": len(lists.get("new_releases") or []),
            "sources_ok": sum(1 for item in collected["sources"] if item.get("ok")),
            "sources_failed": sum(1 for item in collected["sources"] if not item.get("ok")),
        },
        "matched": matched[:50],
        "proposals": proposals[:50],
    }
    run = SteamSyncRun(
        status="done",
        actor_id=actor_id,
        started_at=started,
        finished_at=finished,
        payload=payload,
    )
    db.add(run)
    db.commit()
    payload["run_id"] = run.id
    return payload


def last_sync_run(db) -> SteamSyncRun | None:
    from app.models import SteamSyncRun
    try:
        return (db.query(SteamSyncRun)
                  .order_by(SteamSyncRun.id.desc())
                  .first())
    except Exception:
        return None


def recent_runs(db, limit: int = 10) -> list[SteamSyncRun]:
    from app.models import SteamSyncRun
    try:
        return (db.query(SteamSyncRun)
                  .order_by(SteamSyncRun.id.desc())
                  .limit(limit).all())
    except Exception:
        return []


def run_public(row: SteamSyncRun | None) -> dict | None:
    if row is None:
        return None
    payload = row.payload if isinstance(row.payload, dict) else {}
    return {
        "id": row.id,
        "status": row.status,
        "started_at": _iso(row.started_at),
        "finished_at": _iso(row.finished_at),
        "sources": payload.get("sources") or [],
        "errors": payload.get("errors") or [],
        "counts": payload.get("counts") or {},
        "matched": payload.get("matched") or [],
        "proposals": payload.get("proposals") or [],
        "lists": {
            "most_played": (payload.get("lists") or {}).get("most_played") or [],
            "top_sellers": (payload.get("lists") or {}).get("top_sellers") or [],
            "new_releases": (payload.get("lists") or {}).get("new_releases") or [],
        },
    }


def latest_lists(db) -> dict:
    """The source lists from the newest successful sync run (empty when none)."""
    from app.models import SteamSyncRun
    row = (db.query(SteamSyncRun)
             .filter(SteamSyncRun.status == "done")
             .order_by(SteamSyncRun.id.desc())
             .first())
    if row is None or not isinstance(row.payload, dict):
        return {"most_played": [], "top_sellers": [], "new_releases": []}
    lists = row.payload.get("lists") if isinstance(row.payload.get("lists"), dict) else {}
    return {
        "most_played": [int(v) for v in (lists.get("most_played") or []) if str(v).isdigit()],
        "top_sellers": [int(v) for v in (lists.get("top_sellers") or []) if str(v).isdigit()],
        "new_releases": [int(v) for v in (lists.get("new_releases") or []) if str(v).isdigit()],
    }


def _fetch_review_summary(appid: int, get=None) -> dict | None:
    payload = _fetch_json(REVIEWS_URL.format(appid=int(appid)), get=get, timeout=PROFILE_TIMEOUT_SECONDS)
    if not isinstance(payload, dict):
        return None
    summary = payload.get("query_summary")
    if not isinstance(summary, dict):
        return None
    total = int(summary.get("total_reviews") or 0)
    positive = int(summary.get("total_positive") or 0)
    negative = int(summary.get("total_negative") or 0)
    if total <= 0 and not summary.get("review_score_desc"):
        return None
    percent = int(round((positive / total) * 100)) if total > 0 else None
    return {
        "label": str(summary.get("review_score_desc") or "").strip(),
        "total": total,
        "positive": positive,
        "negative": negative,
        "percent": percent,
    }


def fetch_profile(appid: int, *, get=None) -> dict:
    """Read one Steam app's public facts; returns {ok, payload} or {ok: False, error}."""
    try:
        data = steam_import.fetch_app_details(int(appid), get=get)
    except steam_import.SteamImportError as exc:
        return {"ok": False, "error": exc.message}
    except Exception:
        return {"ok": False, "error": MESSAGE_PROFILE}
    try:
        release = data.get("release_date") if isinstance(data.get("release_date"), dict) else {}
        metacritic_raw = data.get("metacritic") if isinstance(data.get("metacritic"), dict) else {}
        try:
            metacritic_score = int(metacritic_raw.get("score")) if metacritic_raw.get("score") is not None else None
        except (TypeError, ValueError):
            metacritic_score = None
        metacritic = None
        if metacritic_score is not None:
            metacritic = {"score": metacritic_score,
                          "url": str(metacritic_raw.get("url") or "").strip()}
        review = _fetch_review_summary(int(appid), get=get)
        payload = {
            "appid": int(appid),
            "name": str(data.get("name") or "").strip(),
            "store_url": steam_import.STEAM_STORE_URL.format(appid=int(appid)),
            "release_date": str(release.get("date") or "").strip(),
            "coming_soon": bool(release.get("coming_soon")),
            "is_free": bool(data.get("is_free")),
            "developers": [str(v).strip() for v in (data.get("developers") or []) if str(v).strip()][:10],
            "publishers": [str(v).strip() for v in (data.get("publishers") or []) if str(v).strip()][:10],
            "genres": _names(data.get("genres"), 12),
            "categories": _names(data.get("categories"), 16),
            "metacritic": metacritic,
            "review": review,
        }
        return {"ok": True, "payload": payload}
    except Exception:
        return {"ok": False, "error": MESSAGE_PROFILE}


_PROFILE_REFRESH: "queue.Queue[int]" = queue.Queue()
_profile_pending: set[int] = set()
_profile_workers = False
_profile_lock = threading.Lock()


def _profile_refresh_worker() -> None:
    while True:
        appid = _PROFILE_REFRESH.get()
        try:
            from app.db.session import SessionLocal
            db = SessionLocal()
            try:
                profile_for(db, appid)
            finally:
                db.close()
        except Exception:
            log.debug("steam profile background refresh failed for %s", appid, exc_info=True)
        finally:
            with _profile_lock:
                _profile_pending.discard(appid)
            _PROFILE_REFRESH.task_done()


def queue_profile_refresh(appid: int) -> None:
    """Refresh one Steam profile later on a background thread; never blocks the request."""
    global _profile_workers
    try:
        appid = int(appid)
    except (TypeError, ValueError):
        return
    if appid <= 0:
        return
    with _profile_lock:
        if appid in _profile_pending or len(_profile_pending) >= 32:
            return
        _profile_pending.add(appid)
        if not _profile_workers:
            _profile_workers = True
            threading.Thread(target=_profile_refresh_worker, name="steam-profile-refresh",
                             daemon=True).start()
    _PROFILE_REFRESH.put(appid)


def cached_profile(db, appid: int) -> tuple[dict | None, bool]:
    """(payload, fresh) read from the steam_profiles table only; never touches the network."""
    try:
        appid = int(appid)
    except (TypeError, ValueError):
        return None, False
    if appid <= 0:
        return None, False
    from app.models import SteamProfile
    try:
        row = db.get(SteamProfile, appid)
    except Exception:
        return None, False
    if row is None:
        return None, False
    payload = row.payload if row.ok and isinstance(row.payload, dict) else None
    fetched = row.fetched_at
    if fetched is not None and fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    fresh = fetched is not None and _now() - fetched < timedelta(hours=PROFILE_CACHE_HOURS)
    return payload, fresh


def profile_for(db, appid: int, *, get=None, force: bool = False) -> dict | None:
    """Day-cached Steam profile for one App ID, or None when Steam has no facts."""
    try:
        appid = int(appid)
    except (TypeError, ValueError):
        return None
    if appid <= 0:
        return None
    from app.models import SteamProfile
    now = _now()
    cached = None
    try:
        cached = db.get(SteamProfile, appid)
    except Exception:
        cached = None
    if cached is not None and not force:
        fetched = cached.fetched_at
        if fetched is not None and fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        if fetched is not None and now - fetched < timedelta(hours=PROFILE_CACHE_HOURS):
            return cached.payload if cached.ok and isinstance(cached.payload, dict) else None
    result = fetch_profile(appid, get=get)
    payload = result.get("payload") if result.get("ok") else None
    try:
        if cached is None:
            cached = SteamProfile(appid=appid)
            db.add(cached)
        cached.ok = bool(result.get("ok"))
        cached.error = "" if result.get("ok") else str(result.get("error") or MESSAGE_PROFILE)[:240]
        cached.payload = payload if result.get("ok") else None
        cached.fetched_at = now
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
    return payload if result.get("ok") else None


def public_steam(db, row: DownloadListing, *, get=None, allow_fetch: bool = True) -> dict | None:
    """The Steam block of one listing page; None when the listing has no Steam App ID.

    Release 131: the listing page calls this with ``allow_fetch=False``. It only reads the
    cached steam_profiles row and refreshes it in the background, so a listing view never
    waits on Steam's API (blocked/timing out from Iran) while holding a DB connection.
    """
    raw = getattr(row, "steam_appid", None)
    try:
        appid = int(raw) if raw else 0
    except (TypeError, ValueError):
        appid = 0
    if appid <= 0:
        return None
    if allow_fetch:
        profile = profile_for(db, appid, get=get)
    else:
        profile, fresh = cached_profile(db, appid)
        if not fresh:
            queue_profile_refresh(appid)
    store_url = steam_import.STEAM_STORE_URL.format(appid=appid)
    if not profile:
        return {"appid": appid, "store_url": store_url, "available": False}
    return {
        "appid": appid,
        "store_url": store_url,
        "available": True,
        **{key: value for key, value in profile.items() if key not in {"appid", "store_url"}},
    }


def steam_row_order(db, appids: list[int], *, limit: int = 12) -> list[DownloadListing]:
    """Approved listings whose Steam App ID follows the given ordered list."""
    from app.models import DownloadListing
    ids = [int(v) for v in (appids or []) if str(v).isdigit()][:200]
    if not ids:
        return []
    rows = (db.query(DownloadListing)
              .filter(DownloadListing.status == "approved",
                      DownloadListing.steam_appid.in_(ids))
              .all())
    by_appid = {int(row.steam_appid): row for row in rows if row.steam_appid}
    out: list[DownloadListing] = []
    seen: set[int] = set()
    for appid in ids:
        row = by_appid.get(appid)
        if row is None or row.id in seen:
            continue
        seen.add(row.id)
        out.append(row)
        if len(out) >= limit:
            break
    return out
