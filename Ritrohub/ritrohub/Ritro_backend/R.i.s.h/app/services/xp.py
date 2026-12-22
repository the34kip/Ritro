"""Experience points from real actions on the site (release 8).

The owner's ask: «برای لول چیکار کنیم؟ مثلاً اگه کسی امتیاز بده لول بگیره یا کامنت بذاره
یا توی کارهای مختلف سایت بچرخه».  Every point here is awarded on the server from an action
the server already verified; a client never sends an xp amount.  The rules:

* rating a listing (first time per listing): +5
* saving a listing to the library / favourite (first time per listing): +2
* posting a comment on a listing: +10
* starting a community topic: +15; replying in a community topic: +8
* visiting the site on a new day (once per Tehran day): +1
* a report or feedback an admin marks reviewed/resolved: +5
* a submitted listing («ارسال مطلب») an admin approves: +25 (once per submission)

Anti-farming: at most 100 XP per Tehran day across all kinds (the ledger's rows for the
day are summed; an action only receives what is left, 0 once the cap is reached), and each
first-time action is guarded by the unique key (user_id, kind, ref_type, ref_id).  The level
is always recomputed with the launcher's curve (app.services.levels: 50 * k^2 steps), and
users.xp / users.level move together in the caller's transaction.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:  # pragma: no cover - hosts without tzdata fall back to the fixed offset
    TEHRAN = timezone(timedelta(hours=3, minutes=30))

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import User, XpEvent
from app.services import levels

log = logging.getLogger("ritro.xp")

DAILY_CAP = 100

RULES: dict[str, int] = {
    "rating": 5,
    "favourite": 2,
    "comment": 10,
    "community_topic": 15,
    "community_reply": 8,
    "daily_visit": 1,
    "report_reviewed": 5,
    "feedback_reviewed": 5,
    "content_submission": 25,
    "secret_logo": 0,
}

KIND_LABELS_FA: dict[str, str] = {
    "rating": "امتیاز ستاره‌ای به یک مطلب",
    "favourite": "ذخیره در کتابخانه",
    "comment": "گذاشتن نظر",
    "community_topic": "ساخت موضوع در انجمن",
    "community_reply": "پاسخ در انجمن",
    "daily_visit": "سر زدن به سایت",
    "report_reviewed": "گزارش بررسی‌شده",
    "feedback_reviewed": "بازخورد بررسی‌شده",
    "content_submission": "ارسال محتوای تأییدشده",
    "secret_logo": "لوگوی پنهان",
}


def _now(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def local_now(now: datetime | None = None) -> datetime:
    return _now(now).astimezone(TEHRAN)


def day_key(now: datetime | None = None) -> int:
    """The Tehran calendar day as YYYYMMDD; the ref_id of a daily visit."""
    local = local_now(now)
    return local.year * 10000 + local.month * 100 + local.day


def day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    """UTC instants of the start and end of the current Tehran calendar day."""
    local = local_now(now)
    start_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def today_xp(db: Session, user: User, now: datetime | None = None) -> int:
    """How much XP this account has already received today (Tehran day)."""
    if user is None or not getattr(user, "id", None):
        return 0
    start, end = day_bounds(now)
    total = (db.query(func.coalesce(func.sum(XpEvent.points), 0))
               .filter(XpEvent.user_id == user.id,
                       XpEvent.created_at >= start,
                       XpEvent.created_at < end)
               .scalar())
    return int(total or 0)


def _already_awarded(db: Session, user_id: int, kind: str, ref_type: str,
                     ref_id: int | None) -> bool:
    query = db.query(XpEvent.id).filter(
        XpEvent.user_id == user_id,
        XpEvent.kind == kind,
        XpEvent.ref_type == ref_type,
    )
    if ref_id is None:
        query = query.filter(XpEvent.ref_id.is_(None))
    else:
        query = query.filter(XpEvent.ref_id == ref_id)
    return query.first() is not None


def award(db: Session, user: User, kind: str, ref_type: str | None = None,
          ref_id: int | None = None, *, now: datetime | None = None) -> int:
    """Give this account the XP of one verified action; return what was actually given.

    Returns 0 when the action was already awarded (first-time guard), when the daily cap is
    reached, or on a unique-key race.  On success the ledger row is written and ``users.xp``
    and ``users.level`` are updated in the same transaction; the caller commits.
    """
    if kind not in RULES:
        raise ValueError(f"unknown xp kind: {kind!r}")
    if user is None or not getattr(user, "id", None):
        return 0
    now = _now(now)
    ref_key = str(ref_type or "")
    # Flush the caller's own changes outside the savepoint below, so a duplicate race or a
    # ledger problem can only roll back this XP work and never the action that earned it.
    db.flush()
    try:
        with db.begin_nested():
            if _already_awarded(db, user.id, kind, ref_key, ref_id):
                return 0
            used = today_xp(db, user, now)
            remaining = DAILY_CAP - used
            if remaining <= 0:
                return 0
            granted = min(RULES[kind], remaining)
            if granted <= 0:
                return 0
            event = XpEvent(user_id=user.id, kind=kind, ref_type=ref_key, ref_id=ref_id,
                            points=granted, created_at=now)
            db.add(event)
            db.flush()
            current = max(0, int(getattr(user, "xp", 0) or 0))
            user.xp = current + granted
            user.level = levels.level_for_xp(user.xp)
            db.flush()
            return granted
    except (IntegrityError, SQLAlchemyError):
        # The savepoint has already been rolled back; the write the caller made stays and
        # the ledger (or an un-migrated xp_events table) can never turn it into a 500.
        log.exception("xp award failed for kind=%s ref=%s:%s", kind, ref_key, ref_id)
        return 0


def award_daily_visit(db: Session, user: User, *, now: datetime | None = None) -> int:
    """+1 once per Tehran day for a signed-in visit; ref_id is the day key."""
    return award(db, user, "daily_visit", "day", day_key(now), now=now)


def event_payload(event: XpEvent) -> dict:
    return {
        "id": event.id,
        "kind": event.kind,
        "kind_label": KIND_LABELS_FA.get(event.kind, event.kind),
        "points": int(event.points or 0),
        "ref_type": event.ref_type or "",
        "ref_id": event.ref_id,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


def summary(db: Session, user: User, *, limit: int = 10,
            now: datetime | None = None) -> dict:
    """The account page block: balance, level, next threshold and the latest events."""
    xp_total = max(0, int(getattr(user, "xp", 0) or 0))
    level = levels.level_for_xp(xp_total)
    rows = (db.query(XpEvent)
              .filter(XpEvent.user_id == user.id)
              .order_by(XpEvent.created_at.desc(), XpEvent.id.desc())
              .limit(max(1, min(int(limit or 10), 50)))
              .all())
    return {
        "xp": xp_total,
        "level": level,
        "level_start_xp": levels.level_start_xp(level),
        "next_level_xp": levels.next_level_xp(level),
        "daily_cap": DAILY_CAP,
        "today_xp": today_xp(db, user, now),
        "events": [event_payload(row) for row in rows],
    }


SECRET_LOGO_LEVELS = 10  # the 0.5% header logo: click it once and the account jumps 10 levels


def award_secret_logo(db: Session, user: User, *, now: datetime | None = None) -> dict:
    """The hidden logo easter egg: +10 levels, once per account, never capped by the daily XP limit."""
    from app.services import levels as _levels

    if user is None or not getattr(user, "id", None):
        return {"awarded": False, "levels": 0, "level": 0}
    existing = (db.query(XpEvent)
                  .filter(XpEvent.user_id == user.id, XpEvent.kind == "secret_logo")
                  .first())
    if existing:
        return {"awarded": False, "levels": 0, "level": int(user.level or 1)}
    cur_xp = max(0, int(user.xp or 0))
    cur_level = _levels.level_for_xp(cur_xp)
    target_level = cur_level + SECRET_LOGO_LEVELS
    target_xp = _levels.level_start_xp(target_level)
    gained = max(0, target_xp - cur_xp)
    user.xp = target_xp
    user.level = _levels.level_for_xp(target_xp)
    db.add(XpEvent(user_id=user.id, kind="secret_logo", ref_type="logo", ref_id=None,
                   points=gained, created_at=_now(now)))
    return {"awarded": True, "levels": SECRET_LOGO_LEVELS, "level": int(user.level)}
