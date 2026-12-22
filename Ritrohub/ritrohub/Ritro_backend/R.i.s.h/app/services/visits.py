"""Site visit analytics (release 50): cheap, anonymous, aggregated by Tehran day.

Every public page navigation sends one fire-and-forget ping to
``POST /api/visits/ping``. This module owns the rules that keep the table small and the
numbers honest:

* the day is the Tehran calendar date (what the panel reports in);
* admin, api, auth and asset paths are never counted;
* bot user-agents are ignored;
* one IP counts one hit per path per 30 seconds (in memory, per API process);
* a first-seen IP+path in this process on that day adds one to ``unique_guess`` — a
  light estimate, not a stored visitor id and never a cookie;
* the live counter is a 5-minute rolling window of accepted pings (memory only);
* every accepted ping is one upsert-increment on ``site_visits(day, path)``.
"""
from __future__ import annotations

import hashlib
import logging
from collections import deque
from datetime import date, datetime, timedelta, timezone
from threading import Lock
from time import monotonic

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import DownloadListing, SiteVisit

log = logging.getLogger("ritro.visits")

from app.services.visit_rules import (  # noqa: F401 - re-exported for callers
    BOT_MARKERS,
    LISTING_VIEW_SEEN_LIMIT,
    TEHRAN_TZ,
    ListingViewTracker,
    is_bot_user_agent,
    listing_view_key,
    listing_view_tracker,
    record_listing_view,
    tehran_day,
)

RATE_WINDOW_SECONDS = 30
LIVE_WINDOW_SECONDS = 300
MAX_PATH_LENGTH = 255
MIN_DAYS = 1
MAX_DAYS = 90
DEFAULT_DAYS = 30
MAX_TRACKED_KEYS = 20_000
MAX_SEEN_KEYS = 200_000
TOP_PATHS_LIMIT = 15
TOP_LISTINGS_LIMIT = 10

# Paths that are never public pages: the panel, the API itself, sign-in, static assets.
SKIP_PREFIXES = ("/admin", "/api", "/auth", "/assets", "/data", "/_app", "/share")

# Persian labels for the fixed public paths, shared by the panel's path list.
STATIC_PATH_LABELS_FA = {
    "/": "خانه",
    "/downloads": "دانلود‌ها",
    "/games": "بازی‌ها",
    "/mods": "مود‌ها",
    "/localizations": "فارسی‌سازها",
    "/tools": "ابزار",
    "/tags": "برچسب‌ها",
    "/search": "جست‌وجو",
    "/weblog": "وبلاگ",
    "/guides": "راهنما",
    "/support": "پشتیبانی",
    "/community": "انجمن",
    "/about": "درباره",
    "/contact": "تماس",
    "/rules": "قوانین",
    "/feedback": "بازخورد",
    "/submit": "ارسال مطلب",
    "/downloads/": "دانلود‌ها",
}


def normalize_path(raw: str | None) -> str:
    """A page path ready to store: leading slash, no query/hash, trimmed, bounded.

    Returns an empty string for anything that cannot be a public page path.
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    text = text.split("#", 1)[0].split("?", 1)[0].strip()
    if not text:
        return ""
    if "://" in text:
        # someone sent a full URL: keep only its path
        try:
            from urllib.parse import urlsplit
            text = urlsplit(text).path or "/"
        except Exception:
            return ""
    if not text.startswith("/") or text.startswith("//"):
        text = "/" + text.lstrip("/")
    if len(text) > MAX_PATH_LENGTH:
        text = text[:MAX_PATH_LENGTH]
    if len(text) > 1 and text.endswith("/"):
        text = text.rstrip("/") or "/"
    if any(ord(ch) < 32 for ch in text):
        return ""
    return text


def is_skipped_path(path: str) -> bool:
    if not path:
        return True
    for prefix in SKIP_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


class VisitTracker:
    """In-process guard: 30s per-IP-per-path window, daily unique guess, 5-minute live."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._recent: dict[tuple[str, str], float] = {}
        self._seen_day: date | None = None
        self._seen: set[tuple[str, str]] = set()
        self._live: deque[float] = deque()

    def allow(self, ip: str, path: str, now: float | None = None) -> bool:
        moment = monotonic() if now is None else now
        key = (ip or "unknown", path)
        with self._lock:
            last = self._recent.get(key)
            if last is not None and moment - last < RATE_WINDOW_SECONDS:
                return False
            self._recent[key] = moment
            if len(self._recent) > MAX_TRACKED_KEYS:
                cutoff = moment - RATE_WINDOW_SECONDS
                for old_key in [k for k, v in self._recent.items() if v < cutoff]:
                    self._recent.pop(old_key, None)
            return True

    def first_today(self, day: date, ip: str, path: str) -> bool:
        """True when this IP+path has not been seen in this process on this Tehran day."""
        with self._lock:
            if self._seen_day != day:
                self._seen_day = day
                self._seen = set()
            if len(self._seen) >= MAX_SEEN_KEYS:
                return False
            key = (ip or "unknown", path)
            if key in self._seen:
                return False
            self._seen.add(key)
            return True

    def mark_live(self, now: float | None = None) -> None:
        moment = monotonic() if now is None else now
        with self._lock:
            self._live.append(moment)
            cutoff = moment - LIVE_WINDOW_SECONDS
            while self._live and self._live[0] <= cutoff:
                self._live.popleft()

    def live_count(self, now: float | None = None) -> int:
        moment = monotonic() if now is None else now
        with self._lock:
            cutoff = moment - LIVE_WINDOW_SECONDS
            while self._live and self._live[0] <= cutoff:
                self._live.popleft()
            return len(self._live)


tracker = VisitTracker()


def _upsert_hit(db: Session, day: date, path: str, unique_add: int, now_utc: datetime) -> None:
    """One upsert-increment on (day, path). Postgres and SQLite use their ON CONFLICT."""
    values = {
        "day": day,
        "path": path,
        "hits": 1,
        "unique_guess": 1 if unique_add else 0,
        "updated_at": now_utc,
    }
    bind = db.get_bind()
    dialect = getattr(getattr(bind, "dialect", None), "name", "")
    statement = None
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        statement = pg_insert(SiteVisit).values(**values)
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        statement = sqlite_insert(SiteVisit).values(**values)
    if statement is not None:
        statement = statement.on_conflict_do_update(
            index_elements=["day", "path"],
            set_={
                "hits": SiteVisit.hits + 1,
                "unique_guess": SiteVisit.unique_guess + (1 if unique_add else 0),
                "updated_at": now_utc,
            },
        )
        db.execute(statement)
        db.commit()
        return
    # Rare dialect fallback: read then update inside one transaction.
    row = db.query(SiteVisit).filter(SiteVisit.day == day, SiteVisit.path == path).first()
    if row is None:
        db.add(SiteVisit(day=day, path=path, hits=1, unique_guess=1 if unique_add else 0,
                         updated_at=now_utc))
    else:
        row.hits = int(row.hits or 0) + 1
        row.unique_guess = int(row.unique_guess or 0) + (1 if unique_add else 0)
        row.updated_at = now_utc
    db.commit()


def record_hit(db: Session, *, path: str | None, ip: str, user_agent: str | None = None,
               now: datetime | None = None) -> dict:
    """Apply one ping. Never raises for a skipped ping; the caller catches DB errors."""
    result = {"ok": True, "counted": False}
    clean = normalize_path(path)
    if is_skipped_path(clean):
        result["skipped"] = "path"
        return result
    if is_bot_user_agent(user_agent):
        result["skipped"] = "bot"
        return result
    if not tracker.allow(ip, clean):
        result["skipped"] = "rate"
        return result
    now_utc = now or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    day = tehran_day(now_utc)
    fresh = tracker.first_today(day, ip, clean)
    _upsert_hit(db, day, clean, 1 if fresh else 0, now_utc)
    tracker.mark_live()
    result["counted"] = True
    return result


def total_hits(db: Session, day: date) -> int:
    value = (db.query(func.coalesce(func.sum(SiteVisit.hits), 0))
             .filter(SiteVisit.day == day).scalar())
    return int(value or 0)


def live_count() -> int:
    return tracker.live_count()


def _listing_slug_from_path(path: str) -> str:
    """``/downloads/<slug>`` → ``<slug>``; anything else → empty string."""
    prefix = "/downloads/"
    if not path.startswith(prefix):
        return ""
    rest = path[len(prefix):]
    if not rest or "/" in rest:
        return ""
    return rest


def visits_summary(db: Session, days: int = DEFAULT_DAYS, now: datetime | None = None) -> dict:
    """Totals, a per-day series, top paths and top listing pages for the panel."""
    today = tehran_day(now)
    try:
        span = int(days)
    except (TypeError, ValueError):
        span = DEFAULT_DAYS
    span = max(MIN_DAYS, min(span, MAX_DAYS))
    start = today - timedelta(days=span - 1)
    week_start = today - timedelta(days=6)
    month_start = today - timedelta(days=29)

    def window_sum(first_day: date) -> int:
        value = (db.query(func.coalesce(func.sum(SiteVisit.hits), 0))
                 .filter(SiteVisit.day >= first_day, SiteVisit.day <= today).scalar())
        return int(value or 0)

    totals = {
        "today": total_hits(db, today),
        "yesterday": total_hits(db, today - timedelta(days=1)),
        "week": window_sum(week_start),
        "month": window_sum(month_start),
    }

    grouped = (
        db.query(
            SiteVisit.day,
            SiteVisit.path,
            func.sum(SiteVisit.hits).label("hits"),
            func.sum(SiteVisit.unique_guess).label("unique_guess"),
        )
        .filter(SiteVisit.day >= start, SiteVisit.day <= today)
        .group_by(SiteVisit.day, SiteVisit.path)
        .all()
    )

    per_day_hits: dict[date, int] = {}
    per_day_unique: dict[date, int] = {}
    per_path_hits: dict[str, int] = {}
    per_path_unique: dict[str, int] = {}
    for row_day, row_path, row_hits, row_unique in grouped:
        hits = int(row_hits or 0)
        unique = int(row_unique or 0)
        per_day_hits[row_day] = per_day_hits.get(row_day, 0) + hits
        per_day_unique[row_day] = per_day_unique.get(row_day, 0) + unique
        per_path_hits[row_path] = per_path_hits.get(row_path, 0) + hits
        per_path_unique[row_path] = per_path_unique.get(row_path, 0) + unique

    daily = []
    for offset in range(span):
        current = start + timedelta(days=offset)
        daily.append({
            "day": current.isoformat(),
            "hits": per_day_hits.get(current, 0),
            "unique_guess": per_day_unique.get(current, 0),
        })

    ordered_paths = sorted(per_path_hits.items(), key=lambda item: (-item[1], item[0]))
    listing_slugs = sorted({slug for slug in (_listing_slug_from_path(p) for p, _ in ordered_paths) if slug})
    titles: dict[str, str] = {}
    if listing_slugs:
        for slug, title in (db.query(DownloadListing.slug, DownloadListing.title)
                            .filter(DownloadListing.slug.in_(listing_slugs)).all()):
            titles[slug] = title

    top_paths = []
    for path, hits in ordered_paths[:TOP_PATHS_LIMIT]:
        slug = _listing_slug_from_path(path)
        top_paths.append({
            "path": path,
            "hits": int(hits),
            "unique_guess": int(per_path_unique.get(path, 0)),
            "title": titles.get(slug) if slug else None,
            "label": titles.get(slug) if slug else (STATIC_PATH_LABELS_FA.get(path) or ""),
        })

    top_listings = []
    for path, hits in ordered_paths:
        slug = _listing_slug_from_path(path)
        if not slug:
            continue
        top_listings.append({
            "path": path,
            "slug": slug,
            "title": titles.get(slug) or slug,
            "hits": int(hits),
            "unique_guess": int(per_path_unique.get(path, 0)),
        })
        if len(top_listings) >= TOP_LISTINGS_LIMIT:
            break

    return {
        "days": span,
        "today": today.isoformat(),
        "timezone": "Asia/Tehran",
        "totals": totals,
        "daily": daily,
        "top_paths": top_paths,
        "top_listings": top_listings,
        "live": live_count(),
        "live_window_seconds": LIVE_WINDOW_SECONDS,
    }

