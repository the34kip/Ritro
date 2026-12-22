"""Patch notes («اخبار و تغییرات») of a listing, Steam-style.

A listing carries many entries: a version label, a headline, a plain-text body and the date
the publisher gives it. They are read newest first, where "newest" is the entry's own
``released_at`` when it has one and the moment it was written otherwise, so an old changelog
can be typed in after the fact and still line up.

Three numbers on the listing are kept up to date from these rows
(``patch_count``, ``last_update_at``, ``latest_version``) so a card can show «+N تغییر» and
«آخرین تغییر: …» without a query per card. ``recount`` is the only place that writes them.

Everything here is plain text. No markdown library, no HTML: the detail page draws the body
with ``white-space: pre-line``.
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone

from app.models import ListingPatch
from app.services.downloads import DownloadValidationError, clean_text
from app.services.roles import CONTENT_ROLES

PATCH_TITLE_MIN, PATCH_TITLE_MAX = 2, 120
PATCH_BODY_MAX = 20000
VERSION_MAX = 40
STAFF_ROLES = CONTENT_ROLES


def parse_release(raw) -> datetime | None:
    """A date (``YYYY-MM-DD``) or an ISO timestamp in UTC, or None when nothing was given.

    A bare date is the start of that day, which is what sorts an entry typed at any hour of
    it below the next day's. A malformed value is refused with a message the panel can show.
    """
    text = str(raw or "").strip()
    if not text:
        return None
    candidate = text.replace("Z", "+00:00")
    try:
        if len(candidate) == 10:
            return datetime.combine(date.fromisoformat(candidate), time.min, tzinfo=timezone.utc)
        value = datetime.fromisoformat(candidate)
    except ValueError:
        raise DownloadValidationError("released_at", "تاریخ انتشار معتبر نیست.") from None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def clean_patch(data: dict, *, partial: bool = False) -> dict:
    """Normalize one patch payload. ``partial`` only touches the keys that were sent."""
    out: dict = {}
    if not partial or "version" in data:
        out["version"] = clean_text(data.get("version"), field="version", max_length=VERSION_MAX)
    if not partial or "title" in data:
        out["title"] = clean_text(data.get("title"), field="title",
                                  min_length=PATCH_TITLE_MIN, max_length=PATCH_TITLE_MAX)
    if not partial or "body" in data:
        out["body"] = clean_text(data.get("body"), field="body", max_length=PATCH_BODY_MAX,
                                 multiline=True)
    if not partial or "released_at" in data:
        out["released_at"] = parse_release(data.get("released_at"))
    return out


def can_edit(user, listing, db=None) -> bool:
    """Staff with ``publish_listings`` may write any notes; an author may write its own."""
    if user is None:
        return False
    from app.services.roles import has_capability
    return has_capability(user, "publish_listings", db) or (
        listing.contributor_id is not None and listing.contributor_id == user.id)


def newest_first(query):
    """Order a patch query the way the feed reads: released date, then when it was written."""
    from sqlalchemy import func

    return query.order_by(
        func.coalesce(ListingPatch.released_at, ListingPatch.created_at).desc(),
        ListingPatch.id.desc(),
    )


def payload(row: ListingPatch) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "version": row.version or "",
        "title": row.title or "",
        "body": row.body or "",
        "released_at": row.released_at.isoformat() if row.released_at else None,
        # The date the feed writes on the side: the entry's own date, else when it was added.
        "shown_at": (row.released_at or row.created_at).isoformat() if (row.released_at or row.created_at) else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def recount(db, listing) -> dict:
    """Recompute the listing's patch summary from its rows. The caller commits."""
    rows = db.query(ListingPatch).filter(ListingPatch.listing_id == listing.id).all()
    listing.patch_count = len(rows)
    if not rows:
        listing.last_update_at = None
        listing.latest_version = (listing.version or "")[:VERSION_MAX]
        return {"patch_count": 0, "last_update_at": None, "latest_version": listing.latest_version}
    newest = max(rows, key=lambda row: (row.released_at or row.created_at, row.id))
    listing.last_update_at = newest.released_at or newest.created_at
    listing.latest_version = (newest.version or listing.version or "")[:VERSION_MAX]
    return {"patch_count": listing.patch_count, "last_update_at": listing.last_update_at,
            "latest_version": listing.latest_version}
