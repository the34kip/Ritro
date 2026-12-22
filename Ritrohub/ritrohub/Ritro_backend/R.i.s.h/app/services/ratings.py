"""Star ratings of the downloads directory (امتیاز ستاره‌ای).

One rating per account and listing, an integer from 1 to 5. Rating again replaces the
account's own value, never adds a second one. Every write recomputes the two denormalised
columns on the listing itself — ``rating_avg`` and ``rating_count`` — from ``listing_ratings``,
so the number a card shows can never drift from the rows behind it and the feed can sort by
rating without a join or a subquery.

The rating is a number, not a save: saving a listing to the library lives in
``download_favourites`` and is a different action with different artwork and wording.
"""
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import DownloadListing, ListingRating

MIN_VALUE = 1
MAX_VALUE = 5
# A comment shows its author's rating of the item; only ratings at or above this count as
# a strong signal for the "maybe you like" rows.
STRONG_SIGNAL = 4


class RatingError(ValueError):
    """The value is not a star count the table accepts."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def recompute(db: Session, listing: DownloadListing) -> tuple[float, int]:
    """Write this listing's rating_avg / rating_count from the ratings table itself."""
    average, count = (db
                      .query(func.coalesce(func.avg(ListingRating.value), 0.0), func.count(ListingRating.id))
                      .filter(ListingRating.listing_id == listing.id)
                      .one())
    listing.rating_avg = round(float(average or 0.0), 2)
    listing.rating_count = int(count or 0)
    return listing.rating_avg, listing.rating_count


def rate(db: Session, *, listing: DownloadListing, user_id: int, value: int,
         commit: bool = True) -> dict:
    """Set this account's rating of the listing and return the fresh listing numbers."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise RatingError("امتیاز باید یک عدد بین ۱ تا ۵ باشد.") from None
    if value < MIN_VALUE or value > MAX_VALUE:
        raise RatingError("امتیاز باید بین ۱ تا ۵ باشد.")

    now = _now()
    row = (db.query(ListingRating)
             .filter(ListingRating.user_id == user_id, ListingRating.listing_id == listing.id)
             .first())
    if row is None:
        db.add(ListingRating(user_id=user_id, listing_id=listing.id, value=value,
                             created_at=now, updated_at=now))
    else:
        row.value = value
        row.updated_at = now
    db.flush()
    average, count = recompute(db, listing)
    listing.updated_at = listing.updated_at or now
    if commit:
        db.commit()
    return {"slug": listing.slug, "rating_avg": average, "rating_count": count, "my_rating": value}


def clear(db: Session, *, listing: DownloadListing, user_id: int) -> dict:
    """Remove this account's rating (used when an account deletes its own rating)."""
    row = (db.query(ListingRating)
             .filter(ListingRating.user_id == user_id, ListingRating.listing_id == listing.id)
             .first())
    if row is not None:
        db.delete(row)
        db.flush()
    average, count = recompute(db, listing)
    db.commit()
    return {"slug": listing.slug, "rating_avg": average, "rating_count": count, "my_rating": 0}


def mine(db: Session, user_id: int | None, listing_id: int) -> int:
    """This account's rating of one listing, 0 when it has not rated it (or is a guest)."""
    if not user_id:
        return 0
    value = (db.query(ListingRating.value)
               .filter(ListingRating.user_id == user_id, ListingRating.listing_id == listing_id)
               .scalar())
    return int(value or 0)


def mine_many(db: Session, user_id: int | None, listing_ids: list[int]) -> dict[int, int]:
    """My rating for a page of listings in one query, for the list and feed payloads."""
    if not user_id or not listing_ids:
        return {}
    rows = (db.query(ListingRating.listing_id, ListingRating.value)
              .filter(ListingRating.user_id == user_id, ListingRating.listing_id.in_(tuple(listing_ids)))
              .all())
    return {int(listing_id): int(value) for listing_id, value in rows}


def by_user(db: Session, listing_id: int, user_ids: set[int]) -> dict[int, int]:
    """Several accounts' ratings of one listing, keyed by user, for the comment list."""
    if not user_ids:
        return {}
    rows = (db.query(ListingRating.user_id, ListingRating.value)
              .filter(ListingRating.listing_id == listing_id,
                      ListingRating.user_id.in_(tuple(user_ids)))
              .all())
    return {int(user_id): int(value) for user_id, value in rows}


def strong_signals(db: Session, user_id: int, *, limit: int = 60) -> list[tuple[int, int]]:
    """The listings this account rated 4 or 5, newest first, as (listing_id, value).

    The feed turns these into tag weights: a rated item is a stronger signal than a saved
    one, and both are stronger than a page view.
    """
    rows = (db.query(ListingRating.listing_id, ListingRating.value)
              .filter(ListingRating.user_id == user_id, ListingRating.value >= STRONG_SIGNAL)
              .order_by(ListingRating.updated_at.desc())
              .limit(limit).all())
    return [(int(listing_id), int(value)) for listing_id, value in rows]


def summary(db: Session) -> dict:
    """Cheap overview numbers for the admin dashboard."""
    total = db.query(func.count(ListingRating.id)).scalar() or 0
    rated = (db.query(func.count(DownloadListing.id))
               .filter(DownloadListing.rating_count > 0).scalar() or 0)
    average = db.query(func.avg(ListingRating.value)).scalar() or 0
    return {"ratings_total": int(total), "listings_rated": int(rated),
            "ratings_average": round(float(average), 2)}
