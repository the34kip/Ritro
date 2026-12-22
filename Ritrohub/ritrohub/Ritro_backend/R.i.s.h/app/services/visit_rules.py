"""Pure rules shared by the visit analytics and the listing view counter.

No database and no model imports, so the rules can be tested on their own:

* the Tehran calendar day a hit belongs to;
* which user agents are bots (crawlers, previews, monitors) and never count;
* the per-visitor key of a listing view (account id when signed in, else a one-way hash
  of IP + browser, never the raw address);
* the daily de-duplicator that makes a listing page count once per visitor per day.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from threading import Lock

try:
    from zoneinfo import ZoneInfo
    TEHRAN_TZ = ZoneInfo("Asia/Tehran")
except Exception:  # pragma: no cover - a host without tzdata still gets Iran's fixed offset
    TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30), "Asia/Tehran")

# Lower-case fragments that mark a crawler, preview bot, monitor or scripted client.
BOT_MARKERS = (
    "bot", "crawler", "crawl", "spider", "slurp", "bingpreview", "facebookexternalhit",
    "embedly", "quora link preview", "outbrain", "pinterest", "slackbot", "discordbot",
    "telegrambot", "whatsapp", "headlesschrome", "phantomjs", "python-requests",
    "python-urllib", "go-http-client", "curl/", "wget/", "libwww", "httpclient",
    "uptime", "pingdom", "statuscake", "lighthouse", "pagespeed",
)

LISTING_VIEW_SEEN_LIMIT = 300_000


def tehran_day(now: datetime | None = None) -> date:
    """The Tehran calendar date of a moment (UTC when omitted)."""
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(TEHRAN_TZ).date()


def is_bot_user_agent(user_agent: str | None) -> bool:
    text = str(user_agent or "").lower()
    if not text:
        return False
    return any(marker in text for marker in BOT_MARKERS)


def listing_view_key(user_id: int | None, ip: str | None, user_agent: str | None = None) -> str:
    """Stable per-visitor key: the account id when signed in, else a hash of IP + browser."""
    if user_id:
        return f"user:{int(user_id)}"
    raw = f"{(ip or 'unknown').strip()}|{str(user_agent or '').strip().lower()[:200]}"
    return "guest:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


class ListingViewTracker:
    """Remembers which (listing, visitor) pairs were counted on the current Tehran day."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._day: date | None = None
        self._seen: set[tuple[int, str]] = set()

    def first_today(self, listing_id: int, key: str, day: date) -> bool:
        with self._lock:
            if self._day != day:
                self._day = day
                self._seen = set()
            pair = (int(listing_id), key)
            if pair in self._seen:
                return False
            if len(self._seen) >= LISTING_VIEW_SEEN_LIMIT:
                return False
            self._seen.add(pair)
            return True

    def reset(self) -> None:
        with self._lock:
            self._day = None
            self._seen = set()


listing_view_tracker = ListingViewTracker()


def record_listing_view(listing, *, user_id: int | None = None, ip: str | None = None,
                        user_agent: str | None = None, now: datetime | None = None) -> bool:
    """Increment ``listing.view_count`` at most once per visitor per Tehran day.

    Returns True when the counter was incremented (the caller commits the session).
    Staff previews count too: before this the owner's own opens were skipped and a fresh
    game sat at «۰ بازدید» even while he was checking it. Bots and same-day repeats add
    nothing so the number stays honest.
    """
    if user_agent and is_bot_user_agent(user_agent):
        return False
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    day = tehran_day(moment)
    key = listing_view_key(user_id, ip, user_agent)
    if not listing_view_tracker.first_today(int(listing.id), key, day):
        return False
    listing.view_count = int(listing.view_count or 0) + 1
    return True
