"""Stars on comments, and the two-week rule that lets a quiet comment go (R1-lite21).

The owner's rule, in his own words: «نظری که تا دو هفته حتی یک ستاره هم نگیره، خودکار پاک
می‌شه.» One star is enough to keep a comment; no star at all for fourteen days and it is
removed by the sweep in this module.

What this module owns:

* **the rule itself** — :func:`should_purge`, one pure decision used by both the database
  sweep and the tests, so the explanation and the behaviour cannot drift apart;
* **the sweep** — :func:`purge` (dry-run capable) and :func:`maybe_sweep`, which runs at
  most once an hour inside the API process, so a comments read doubles as housekeeping;
* **the preview** — :func:`purge_preview`, what the panel shows as «نظرهای در معرض حذف»:
  the comments the sweep would remove in the next 48 hours, with the moment they go.

Four exemptions, all of them the owner's: a comment written by staff, a comment an admin
pinned «نگه‌دار» (``kept``) or to the top of the thread (``pinned``), a comment that has any
reply at all, and a comment on a listing that is itself younger than two weeks. Because a
comment with a reply is never removed, a reply can never be orphaned and no subtree is ever
rewritten.

Nothing here counts stars itself: ``download_comments.star_count`` is the denormalised sum
that the star endpoint keeps in step with ``comment_stars``.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from threading import Lock

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import CommentStar, DownloadComment, DownloadListing, User
from app.services import urls as site_urls
from app.services.roles import CONTENT_ROLES

log = logging.getLogger(__name__)

# The owner removed the auto-delete rule on 18 December 2026: comments are kept forever
# and nothing is ever swept by age or by having no stars. One switch keeps every entry
# point (should_purge, purge, purge_preview, maybe_sweep and the CLI) a true no-op.
AUTO_PURGE_ENABLED = False
PURGE_AFTER_DAYS = 14
PREVIEW_HOURS = 48
SWEEP_INTERVAL_SECONDS = 3600
SWEEP_BATCH = 500
# The staff roles exempt from the sweep: content_admin, admin, owner.
STAFF_ROLES = tuple(sorted(CONTENT_ROLES))

_last_sweep = 0.0
_sweep_lock = Lock()


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def age_anchor(comment: DownloadComment) -> datetime | None:
    """When this comment's two-week clock started: the unpin moment, else its own date."""
    return _as_utc(getattr(comment, "age_anchor_at", None) or comment.created_at)


def should_purge(*, age_anchor_at, created_at, now: datetime, star_count: int = 0,
                 kept: bool = False, pinned: bool = False, author_is_staff: bool = False,
                 has_reply: bool = False, listing_created_at=None) -> bool:
    """The whole rule in one place: True means the sweep may remove this comment.

    ``now`` is the server clock. Every exemption is checked before the age, so a pinned or
    kept comment is safe whatever its date; the listing's own age is the last gate, because
    a fresh listing's thread has not had two weeks to earn its stars yet.
    """
    if not AUTO_PURGE_ENABLED:
        return False
    if kept or pinned or author_is_staff or has_reply:
        return False
    if int(star_count or 0) > 0:
        return False
    anchor = _as_utc(age_anchor_at) or _as_utc(created_at)
    if anchor is None or (now - anchor) < timedelta(days=PURGE_AFTER_DAYS):
        return False
    listing_created = _as_utc(listing_created_at)
    if listing_created is not None and (now - listing_created) < timedelta(days=PURGE_AFTER_DAYS):
        return False
    return True


def _candidates(db: Session, *, before: datetime, limit: int = SWEEP_BATCH) -> list[DownloadComment]:
    """Zero-star comments older than the cutoff, kept/pinned ones left out by the query.

    A private note («فقط برای یک نفر») is never a candidate: the two-week rule is about the
    public conversation earning its stars, and a note written to one person has no public
    audience to earn anything from.
    """
    return (db.query(DownloadComment)
              .filter(DownloadComment.star_count <= 0,
                      DownloadComment.kept.is_(False),
                      DownloadComment.pinned.is_(False),
                      DownloadComment.visible_to_user_id.is_(None),
                      or_(DownloadComment.age_anchor_at < before,
                          (DownloadComment.age_anchor_at.is_(None)
                           & (DownloadComment.created_at < before))))
              .order_by(DownloadComment.created_at.asc())
              .limit(limit).all())


def _context(db: Session, rows: list[DownloadComment]) -> tuple[set[int], set[int], dict[int, datetime]]:
    """Staff ids, the ids of comments that are someone's parent, and listing dates."""
    staff_ids = {int(uid) for (uid,) in db.query(User.id).filter(User.role.in_(STAFF_ROLES)).all()}
    parent_ids = {int(pid) for (pid,) in
                  db.query(DownloadComment.parent_id)
                    .filter(DownloadComment.parent_id.isnot(None)).distinct().all() if pid}
    listing_ids = {row.listing_id for row in rows}
    listing_dates = ({int(lid): created for lid, created in
                      db.query(DownloadListing.id, DownloadListing.created_at)
                        .filter(DownloadListing.id.in_(listing_ids)).all()} if listing_ids else {})
    return staff_ids, parent_ids, listing_dates


def _doomed(db: Session, rows: list[DownloadComment], now: datetime) -> list[DownloadComment]:
    if not rows:
        return []
    staff_ids, parent_ids, listing_dates = _context(db, rows)
    return [row for row in rows
            if should_purge(age_anchor_at=row.age_anchor_at, created_at=row.created_at,
                            now=now, star_count=row.star_count, kept=row.kept,
                            pinned=row.pinned, author_is_staff=row.author_id in staff_ids,
                            has_reply=row.id in parent_ids,
                            listing_created_at=listing_dates.get(row.listing_id))]


def purge(db: Session, *, now: datetime | None = None, dry_run: bool = False) -> dict:
    """Remove every comment the rule allows, or list them without touching a row.

    Returns ``{"dry_run", "deleted", "items"}``; each item names the comment, its listing and
    the moment its two weeks were up, which is exactly what the report and the log say.
    With the auto-delete rule off (the default since 18 December 2026) it always answers
    an empty report and touches no row.
    """
    if not AUTO_PURGE_ENABLED:
        return {"dry_run": bool(dry_run), "deleted": 0, "items": []}
    stamp = _as_utc(now) or datetime.now(timezone.utc)
    cutoff = stamp - timedelta(days=PURGE_AFTER_DAYS)
    rows = _candidates(db, before=cutoff)
    doomed = _doomed(db, rows, stamp)
    items = []
    for row in doomed:
        anchor = age_anchor(row) or stamp
        items.append({"id": row.id, "listing_id": row.listing_id, "author_id": row.author_id,
                      "star_count": int(row.star_count or 0),
                      "created_at": _as_utc(row.created_at).isoformat() if row.created_at else None,
                      "expired_at": (anchor + timedelta(days=PURGE_AFTER_DAYS)).isoformat()})
    if doomed and not dry_run:
        ids = [row.id for row in doomed]
        # Stars first: a SQLite development database may not enforce the cascade itself.
        db.query(CommentStar).filter(CommentStar.comment_id.in_(ids)).delete(synchronize_session=False)
        db.query(DownloadComment).filter(DownloadComment.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
        log.info("comment_lifecycle: removed %s quiet comments", len(ids))
    return {"dry_run": bool(dry_run), "deleted": 0 if dry_run else len(items), "items": items}


def maybe_sweep(db: Session) -> None:
    """Run the sweep at most once an hour in this process; failures never break a read.

    Auto-delete is off, so this is a no-op and never opens a query.
    """
    if not AUTO_PURGE_ENABLED:
        return
    global _last_sweep
    stamp = time.monotonic()
    if stamp - _last_sweep < SWEEP_INTERVAL_SECONDS:
        return
    with _sweep_lock:
        if stamp - _last_sweep < SWEEP_INTERVAL_SECONDS:
            return
        _last_sweep = stamp
    try:
        purge(db)
    except Exception:                                  # pragma: no cover - defensive
        db.rollback()
        log.exception("comment_lifecycle: hourly sweep failed")


def purge_preview(db: Session, *, now: datetime | None = None, hours: int = PREVIEW_HOURS) -> list[dict]:
    """The comments that will go in the next ``hours``: the panel's «در معرض حذف» list.

    Auto-delete is off, so the panel's list is always empty.
    """
    if not AUTO_PURGE_ENABLED:
        return []
    stamp = _as_utc(now) or datetime.now(timezone.utc)
    horizon = stamp - timedelta(days=PURGE_AFTER_DAYS) + timedelta(hours=max(1, int(hours)))
    rows = _candidates(db, before=horizon, limit=60)
    doomed = _doomed(db, rows, stamp)
    if not doomed:
        return []
    listing_ids = {row.listing_id for row in doomed}
    listings = {int(row.id): row for row in
                db.query(DownloadListing)
                  .filter(DownloadListing.id.in_(listing_ids)).all()}
    authors = {int(uid): (name or username) for uid, name, username in
               db.query(User.id, User.display_name, User.username)
                 .filter(User.id.in_({row.author_id for row in doomed})).all()}
    items = []
    for row in doomed:
        anchor = age_anchor(row) or stamp
        listing = listings.get(row.listing_id)
        slug, title = (listing.slug, listing.title) if listing else ("", "")
        # The address the panel links to: the canonical /<slug>/<Kind>/<id>.
        listing_url = site_urls.listing_path(listing) if listing else ""
        body = (row.body or "").strip().replace("\n", " ")
        items.append({"id": row.id, "listing_id": row.listing_id, "listing_slug": slug,
                      "listing_title": title, "listing_url": listing_url,
                      "author": authors.get(row.author_id, "کاربر Ritro"),
                      "excerpt": body[:90] + ("…" if len(body) > 90 else ""),
                      "star_count": int(row.star_count or 0),
                      "expires_at": (anchor + timedelta(days=PURGE_AFTER_DAYS)).isoformat()})
    items.sort(key=lambda item: item["expires_at"])
    return items


def keep(db: Session, comment: DownloadComment, *, kept: bool = True) -> dict:
    """The panel's «نگه‌دار»: exempt this comment from the sweep for good (or let it go)."""
    comment.kept = bool(kept)
    db.commit()
    return {"ok": True, "id": comment.id, "kept": bool(kept)}
