"""Community rules: anti-spam guard, uniqueness and author cards.

The post/topic guard reuses the comment guard's own light server-clock checks (honeypot,
muted accounts, any non-empty text up to the comment caps, the very high hourly/day caps
per account and per device) and the same exact-duplicate-within-seconds check over the
account's recent rows. Every refusal is a Persian message; a 429 carries retry_after.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import CommunityPost, CommunityTopic, SessionToken, User
from app.services import comment_guard
from app.services.community_text import (
    build_author_card,
    slugify_title,
    validate_title,
)
from app.services.sessions import request_device_id

TITLE_MIN = 3
SLUG_UNIQUE_ATTEMPTS = 60
_NORMALIZE = re.compile(r"[^\w\u0600-\u06FF]+", re.UNICODE)
LOCKED_MESSAGE = "این موضوع قفل شده؛ نمی‌شه بهش جواب داد."
DELETED_MESSAGE = "این موضوع حذف شده."
DUPLICATE_MESSAGE = "همین متن رو چند لحظه پیش فرستادی؛ اگه چیز تازه‌ای داری بنویس."
# A repeat is only the exact same text «چند لحظه پیش»: a few seconds, not minutes.
DUPLICATE_WINDOW_SECONDS = comment_guard.DUPLICATE_WINDOW_SECONDS


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def make_unique_slug(db: Session, title: str) -> str:
    """A slug no other topic holds yet; Persian titles keep their letters."""
    base = slugify_title(title)
    candidate = base
    for index in range(2, SLUG_UNIQUE_ATTEMPTS + 1):
        exists = (db.query(CommunityTopic.id)
                    .filter(CommunityTopic.slug == candidate).first())
        if not exists:
            return candidate
        suffix = f"-{index}"
        candidate = (base[: max(1, 120 - len(suffix))] + suffix)
    return f"{base}-{int(_now().timestamp())}"


def _recent(db: Session, user_id: int, hours: int) -> list[tuple[datetime, str]]:
    cutoff = _now() - timedelta(hours=hours)
    rows: list[tuple[datetime, str]] = []
    topics = (db.query(CommunityTopic.created_at, CommunityTopic.body)
                .filter(CommunityTopic.author_user_id == user_id,
                        CommunityTopic.created_at >= cutoff)
                .order_by(CommunityTopic.created_at.desc()).limit(40).all())
    posts = (db.query(CommunityPost.created_at, CommunityPost.body)
               .filter(CommunityPost.author_user_id == user_id,
                       CommunityPost.created_at >= cutoff)
               .order_by(CommunityPost.created_at.desc()).limit(40).all())
    for created, body in list(topics) + list(posts):
        stamp = _as_utc(created)
        if stamp:
            rows.append((stamp, str(body or "")))
    rows.sort(key=lambda item: item[0], reverse=True)
    return rows[:80]


def _normal(text: str) -> str:
    return _NORMALIZE.sub(" ", text.lower()).strip()


def _check_account_limits(db: Session, user: User, raw_body: str) -> None:
    stamp = _now()
    rows = _recent(db, user.id, 48)
    hour_ago = stamp - timedelta(hours=1)
    in_hour = [row for row in rows if row[0] >= hour_ago]
    new_account = comment_guard.is_new_account(user)
    limit_hour = comment_guard.NEW_ACCOUNT_PER_HOUR if new_account else comment_guard.PER_HOUR
    if len(in_hour) >= limit_hour:
        oldest = min(row[0] for row in in_hour)
        wait = int((oldest + timedelta(hours=1) - stamp).total_seconds())
        raise _too_many(
            comment_guard.NEW_ACCOUNT_MESSAGE if new_account
            else "تعداد پست‌های این ساعت پره؛ کمی بعد دوباره بفرست.", wait)
    day_ago = stamp - timedelta(hours=24)
    in_day = [row for row in rows if row[0] >= day_ago]
    if len(in_day) >= comment_guard.PER_DAY:
        oldest = min(row[0] for row in in_day)
        wait = int((oldest + timedelta(hours=24) - stamp).total_seconds())
        raise _too_many("سقف پست‌های روزانه پر شده؛ فردا دوباره بیا.", wait)
    wanted = _normal(raw_body)
    if len(wanted) >= 4:
        # Only the exact same full text within a few seconds is refused; near-identical
        # posts and repeated words inside a post are allowed.
        recent_cutoff = stamp - timedelta(seconds=DUPLICATE_WINDOW_SECONDS)
        for created_at, body in rows[:24]:
            if created_at < recent_cutoff:
                continue
            if _normal(body) == wanted:
                raise HTTPException(status_code=409, detail=DUPLICATE_MESSAGE)


def _too_many(message: str, retry: int) -> HTTPException:
    wait = max(1, int(retry))
    return HTTPException(status_code=429, detail={"message": message, "retry_after": wait},
                         headers={"Retry-After": str(wait)})


def _common_checks(request: Request, user: User, form_token: str, honeypot: str) -> None:
    if (honeypot or "").strip():
        raise HTTPException(status_code=422, detail=comment_guard.FAST_MESSAGE)
    if bool(getattr(user, "comment_muted", False)):
        raise HTTPException(status_code=403, detail=comment_guard.MUTE_MESSAGE)


def guard_topic(db: Session, request: Request, user: User, raw_title: str, raw_body: str,
                form_token: str, honeypot: str) -> tuple[str, str]:
    """Validate a new topic; returns (clean title, clean body)."""
    _common_checks(request, user, form_token, honeypot)
    try:
        title = validate_title(raw_title)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    body = comment_guard.check_shape(comment_guard.clean_body(raw_body))
    comment_guard.check_request(request, device=request_device_id(request), user=user,
                                bucket="community")
    _check_account_limits(db, user, body)
    return title, body


def guard_reply(db: Session, request: Request, user: User, raw_body: str,
                form_token: str, honeypot: str) -> str:
    """Validate a reply body; returns the cleaned body."""
    _common_checks(request, user, form_token, honeypot)
    body = comment_guard.check_shape(comment_guard.clean_body(raw_body))
    comment_guard.check_request(request, device=request_device_id(request), user=user,
                                bucket="community")
    _check_account_limits(db, user, body)
    return body


def author_cards(db: Session, user_ids) -> dict[int, dict]:
    """Author cards for a set of user ids, with counts in three grouped queries (no N+1)."""
    ids = {int(uid) for uid in user_ids if uid}
    if not ids:
        return {}
    users = db.query(User).filter(User.id.in_(ids)).all()
    topic_counts = dict(
        db.query(CommunityTopic.author_user_id, func.count(CommunityTopic.id))
          .filter(CommunityTopic.author_user_id.in_(ids),
                  CommunityTopic.deleted_at.is_(None))
          .group_by(CommunityTopic.author_user_id).all())
    post_counts = dict(
        db.query(CommunityPost.author_user_id, func.count(CommunityPost.id))
          .filter(CommunityPost.author_user_id.in_(ids),
                  CommunityPost.deleted_at.is_(None))
          .group_by(CommunityPost.author_user_id).all())
    last_seen = dict(
        db.query(SessionToken.user_id, func.max(SessionToken.last_seen_at))
          .filter(SessionToken.user_id.in_(ids))
          .group_by(SessionToken.user_id).all())
    cards: dict[int, dict] = {}
    for user in users:
        latest = last_seen.get(user.id)
        if getattr(user, "last_login_at", None) and (latest is None or user.last_login_at > latest):
            latest = user.last_login_at
        cards[user.id] = build_author_card(
            user,
            topics_count=topic_counts.get(user.id, 0),
            posts_count=post_counts.get(user.id, 0),
            last_seen_at=latest,
        )
    return cards
