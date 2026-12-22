"""Public user collections (release 110).

A signed-in account can create a public collection at /collections/<slug> from approved
listings: a name, an optional custom slug, a short description and up to 50 listing ids.
No admin approval is needed; only listings whose status is ``approved`` are stored and
shown, and a listing unpublished later drops out of the public view.

Routes:
* GET    /api/collections              — public list (newest first, item counts, cover peek)
* GET    /api/collections/{slug}       — public collection with its approved listing cards
* GET    /api/account/collections      — the signed-in account's own collections
* POST   /api/collections              — create (signed in)
* PATCH  /api/collections/{slug}       — edit own collection (owner only)
* DELETE /api/collections/{slug}       — remove own collection (owner only)
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import field_error, optional_user, require_scope, token_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import Collection, CollectionListing, DownloadListing, User
from app.services import urls as site_urls
from app.services.pagination import clean_page, clean_per_page
from app.services.public_cards import cards_for
from app.services.roles import is_content
from app.services.user_collections import (
    MAX_COLLECTION_ITEMS,
    CollectionError,
    clean_description,
    clean_listing_ids,
    clean_name,
    normalize_collection_payload,
    unique_collection_slug,
)

router = APIRouter(prefix="/api", tags=["collections"])

PUBLIC_STATUS = "approved"
DEFAULT_PER_PAGE = 24


class CollectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(default="", max_length=200)
    slug: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=1000)
    listing_ids: list[int] = Field(default_factory=list)


class CollectionUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    listing_ids: list[int] | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _owner_payload(owner: User | None) -> dict:
    if owner is None:
        return {"username": "", "display_name": "", "public_id": "", "url": ""}
    return {
        "username": owner.username,
        "display_name": owner.display_name or owner.username,
        "public_id": owner.public_id,
        "url": f"/creator/{owner.username}",
        "member_url": site_urls.member_path(owner.public_id),
    }


def _approved_rows(db: Session, ids: list[int]) -> list[DownloadListing]:
    if not ids:
        return []
    rows = (db.query(DownloadListing)
              .filter(DownloadListing.id.in_(ids), DownloadListing.status == PUBLIC_STATUS)
              .all())
    by_id = {row.id: row for row in rows}
    return [by_id[value] for value in ids if value in by_id]


def _item_rows(db: Session, collection_id: int, *, only_approved: bool = True):
    query = (db.query(CollectionListing, DownloadListing)
               .join(DownloadListing, DownloadListing.id == CollectionListing.listing_id)
               .filter(CollectionListing.collection_id == collection_id))
    if only_approved:
        query = query.filter(DownloadListing.status == PUBLIC_STATUS)
    return query.order_by(CollectionListing.sort_order.asc(), CollectionListing.id.asc()).all()


def _summary(db: Session, collection: Collection, owner: User | None) -> dict:
    pairs = _item_rows(db, collection.id)
    covers = []
    for _item, listing in pairs[:4]:
        cover = (listing.images or [""])[0] if listing.images else ""
        if cover:
            covers.append(cover)
    return {
        "id": collection.id,
        "name": collection.name,
        "slug": collection.slug,
        "description": collection.description or "",
        "url": f"/collections/{collection.slug}",
        "items_count": len(pairs),
        "covers": covers,
        "owner": _owner_payload(owner),
        "created_at": _iso(collection.created_at),
        "updated_at": _iso(collection.updated_at),
    }


def _detail(db: Session, collection: Collection, viewer: User | None) -> dict:
    owner = db.get(User, collection.user_id)
    pairs = _item_rows(db, collection.id)
    rows = [listing for _item, listing in pairs]
    cards = cards_for(db, rows)
    payload = _summary(db, collection, owner)
    payload.update({
        "items": cards,
        "item_ids": [row.id for row in rows],
        "is_owner": bool(viewer is not None and (viewer.id == collection.user_id or is_content(viewer))),
    })
    return payload


def _set_items(db: Session, collection: Collection, ids: list[int]) -> int:
    """Replace a collection's items with the approved subset of ``ids``; returns skipped count."""
    rows = _approved_rows(db, ids)
    (db.query(CollectionListing)
       .filter(CollectionListing.collection_id == collection.id)
       .delete(synchronize_session=False))
    for index, row in enumerate(rows):
        db.add(CollectionListing(collection_id=collection.id, listing_id=row.id,
                                 sort_order=index, created_at=_now()))
    return len(ids) - len(rows)


def _owned_collection(db: Session, slug: str, user: User) -> Collection:
    row = db.query(Collection).filter(Collection.slug == slug).first()
    if row is None:
        raise HTTPException(status_code=404, detail="این مجموعه پیدا نشد.")
    if row.user_id != user.id and not is_content(user):
        raise HTTPException(status_code=403, detail="فقط سازندهٔ مجموعه می‌تونه این کار رو بکنه.")
    return row


def _payload_error(exc: CollectionError):
    return field_error(exc.field, exc.message)


@router.get("/collections")
def list_collections(limit: int = DEFAULT_PER_PAGE, page: int = 1,
                     db: Session = Depends(get_db)):
    """Public collections, newest first, with item counts and a few covers."""
    per_page = clean_per_page(limit, default=DEFAULT_PER_PAGE, maximum=60)
    current = clean_page(page)
    base = (db.query(Collection)
              .join(User, User.id == Collection.user_id)
              .filter(User.is_active.is_(True)))
    total = int(base.order_by(None).with_entities(func.count(Collection.id)).scalar() or 0)
    pages = max(1, math.ceil(total / per_page)) if total else 1
    current = min(current, pages)
    rows = (base.order_by(Collection.created_at.desc(), Collection.id.desc())
                .offset((current - 1) * per_page).limit(per_page).all())
    owners = {row.user_id: db.get(User, row.user_id) for row in rows}
    return {
        "items": [_summary(db, row, owners.get(row.user_id)) for row in rows],
        "total": total,
        "page": current,
        "limit": per_page,
        "pages": pages,
        "has_next": current < pages,
    }


@router.get("/collections/{slug}")
def get_collection(slug: str, viewer: User | None = Depends(optional_user),
                   db: Session = Depends(get_db)):
    """One collection with its approved listing cards in order."""
    value = str(slug or "").strip()
    row = db.query(Collection).filter(Collection.slug == value).first() if value else None
    if row is None:
        raise HTTPException(status_code=404, detail="این مجموعه پیدا نشد.")
    owner = db.get(User, row.user_id)
    if owner is None or not owner.is_active:
        raise HTTPException(status_code=404, detail="این مجموعه پیدا نشد.")
    return _detail(db, row, viewer)


@router.get("/account/collections")
def my_collections(user: User = Depends(token_user), db: Session = Depends(get_db)):
    """The signed-in account's own collections, including the raw item ids for editing."""
    rows = (db.query(Collection)
              .filter(Collection.user_id == user.id)
              .order_by(Collection.created_at.desc(), Collection.id.desc())
              .all())
    items = []
    for row in rows:
        pairs = _item_rows(db, row.id)
        data = _summary(db, row, user)
        data["item_ids"] = [item.listing_id for item in
                            (db.query(CollectionListing)
                               .filter(CollectionListing.collection_id == row.id)
                               .order_by(CollectionListing.sort_order.asc(),
                                         CollectionListing.id.asc()).all())]
        data["approved_count"] = len(pairs)
        items.append(data)
    return {"items": items, "total": len(items)}


@router.post("/collections", status_code=201)
def create_collection(data: CollectionIn, request: Request,
                      user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Create a public collection for the signed-in account."""
    require_scope(request, "comment")
    limiter.check(request, bucket="collection-create", limit=12, window_seconds=3600,
                  message="از این دستگاه زیاد مجموعه ساخته شد؛ کمی بعد دوباره امتحان کن.")
    try:
        clean = normalize_collection_payload(data.model_dump())
    except CollectionError as exc:
        raise _payload_error(exc) from None
    explicit_slug = bool(str(data.slug or "").strip())
    if explicit_slug:
        taken = db.query(Collection.id).filter(Collection.slug == clean["slug"]).first()
        if taken:
            raise field_error("slug", "این آدرس یکتا قبلاً گرفته شده؛ یه اسم دیگه انتخاب کن.")
        slug = clean["slug"]
    else:
        slug = unique_collection_slug(db, Collection, clean["slug"])
    now = _now()
    row = Collection(user_id=user.id, name=clean["name"], slug=slug,
                     description=clean["description"], created_at=now, updated_at=now)
    db.add(row)
    db.flush()
    skipped = _set_items(db, row, clean["listing_ids"])
    db.commit()
    db.refresh(row)
    payload = _detail(db, row, user)
    payload["skipped"] = skipped
    payload["message"] = "مجموعه ساخته شد."
    return payload


@router.patch("/collections/{slug}")
def update_collection(slug: str, data: CollectionUpdateIn, request: Request,
                      user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Edit the name/description/items of an own collection."""
    require_scope(request, "comment")
    limiter.check(request, bucket="collection-edit", limit=40, window_seconds=3600,
                  message="از این دستگاه زیاد ویرایش رفت؛ کمی بعد دوباره امتحان کن.")
    row = _owned_collection(db, slug, user)
    try:
        if data.name is not None:
            row.name = clean_name(data.name)
        if data.description is not None:
            row.description = clean_description(data.description)
        ids = clean_listing_ids(data.listing_ids) if data.listing_ids is not None else None
    except CollectionError as exc:
        raise _payload_error(exc) from None
    skipped = _set_items(db, row, ids) if ids is not None else 0
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    payload = _detail(db, row, user)
    payload["skipped"] = skipped
    payload["message"] = "مجموعه ذخیره شد."
    return payload


@router.delete("/collections/{slug}")
def delete_collection(slug: str, user: User = Depends(token_user),
                      db: Session = Depends(get_db)):
    """Remove an own collection (staff may remove any)."""
    row = _owned_collection(db, slug, user)
    (db.query(CollectionListing)
       .filter(CollectionListing.collection_id == row.id)
       .delete(synchronize_session=False))
    db.delete(row)
    db.commit()
    return {"ok": True, "message": "مجموعه حذف شد."}
