"""The tag registry API: the public tag index and pages, and the staff tag panel.

Public reads only ever return approved tags. A tag page lists that tag's approved
listings with the kind chips and the same sorting the directory offers. Staff can
approve or unapprove a tag, rename it, edit its aliases and merge one tag into another
(which rewrites the listings, so a merge does not lose anything).
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user
from app.db.session import get_db
from app.models import Tag, User
from app.api.downloads import _payload
from app.services.accounts import audit
from app.services.downloads import KIND_LABELS_FA
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CONTENT_ROLES, has_capability
from app.services.sources import source_map
from app.services import tags as tag_service

router = APIRouter(prefix="/api", tags=["tags"])
# One vocabulary since 0051: member | content_admin | admin | owner. A content admin
# writes tags, so this is the shared content set and never a name of its own.
STAFF_ROLES = CONTENT_ROLES
SORTS = {"newest", "popular", "title", "rating"}


class TagApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: bool


class TagPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=60)
    aliases: list[str] | None = Field(default=None, max_length=tag_service.MAX_ALIASES)


class TagMergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: int
    target_id: int


def _is_staff(user: User | None, db=None) -> bool:
    return has_capability(user, "manage_tags", db)


@router.get("/tags")
def list_tags(q: str = "", limit: int = 40, include_pending: int = 0,
              user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """The tag index and the publishing form's autocomplete: popular tags with counts.

    ``q`` filters by name (the form suggests while typing). ``include_pending=1`` adds
    tags still waiting for approval, and only staff get that.
    """
    pending = bool(include_pending) and _is_staff(user, db)
    rows = tag_service.popular(db, limit=limit, q=q, include_pending=pending)
    return {"items": [tag_service.payload(row) for row in rows], "total": len(rows)}


@router.get("/tags/{slug}")
def tag_detail(slug: str, kind: str = "", sort: str = "newest", limit: int = 24, offset: int = 0,
               user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """One tag and its listings; aliases resolve to the same tag."""
    tag = tag_service.find_tag(db, slug)
    if tag is None or not tag.approved:
        raise HTTPException(status_code=404, detail="این برچسب پیدا نشد.")
    limit = max(1, min(int(limit or 24), 60))
    offset = max(0, int(offset or 0))
    rows, total = tag_service.listings_with_tag(db, tag, kind=kind.strip(), sort=sort if sort in SORTS else "newest",
                                                limit=limit, offset=offset)
    favourites: set[int] = set()
    if user is not None and rows:
        from app.models import ListingFavourite
        favourites = {int(pid) for (pid,) in db.query(ListingFavourite.listing_id)
                      .filter(ListingFavourite.user_id == user.id,
                              ListingFavourite.listing_id.in_([row.id for row in rows])).all()}
    registry = source_map(db)
    return {
        "tag": tag_service.payload(tag),
        "items": [_payload(row, full=False, registry=registry, favourite=row.id in favourites) for row in rows],
        "total": total,
        "kind": kind.strip(),
        "sort": sort if sort in SORTS else "newest",
        "kinds": [{"value": value, "label": label} for value, label in KIND_LABELS_FA.items()],
    }


# --- staff panel ---

@router.get("/admin/tags")
def admin_tags(q: str = "", status: str = "all", page: int = 1,
               per_page: int = DEFAULT_PER_PAGE, limit: int | None = None,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The tag list, paged on the server (search ``q`` and ``status`` stay in the query)."""
    if not _is_staff(user, db):
        raise HTTPException(status_code=403,
                            detail="مدیریت برچسب‌ها برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    if limit is not None:
        per_page = limit
    query = db.query(Tag)
    if status == "approved":
        query = query.filter(Tag.approved.is_(True))
    elif status == "pending":
        query = query.filter(Tag.approved.is_(False))
    elif status not in {"all", ""}:
        raise HTTPException(status_code=422, detail="Unknown status filter")
    needle = str(q or "").strip()
    if needle:
        query = query.filter(func.lower(Tag.name).like(f"%{needle.lower()}%"))
    rows, meta = paginate(query.order_by(Tag.approved.asc(), Tag.usage_count.desc(), Tag.name.asc()),
                          page, per_page)
    counts = {
        "all": db.query(func.count(Tag.id)).scalar() or 0,
        "approved": db.query(func.count(Tag.id)).filter(Tag.approved.is_(True)).scalar() or 0,
    }
    counts["pending"] = int(counts["all"]) - int(counts["approved"])
    return {"items": [tag_service.payload(row) for row in rows], "counts": counts, **meta}


@router.post("/admin/tags/{tag_id}/approve")
def admin_tag_approve(tag_id: int, data: TagApproveIn, request: Request,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Approve a pending tag (it starts counting publicly) or take an approval back."""
    if not _is_staff(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    row = db.get(Tag, tag_id)
    if not row:
        raise HTTPException(status_code=404, detail="برچسب پیدا نشد.")
    row.approved = bool(data.approved)
    row.updated_at = datetime.now(timezone.utc)
    if row.approved:
        tag_service.clear_pending_for(db, row)
    tag_service.recount_tags(db, [row.name])
    audit(db, user.id, "tag.approved" if row.approved else "tag.unapproved", request, f"tag {row.id}")
    db.commit()
    return {"tag": tag_service.payload(row)}


@router.patch("/admin/tags/{tag_id}")
def admin_tag_update(tag_id: int, data: TagPatchIn, request: Request,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Rename a tag or edit its aliases; a rename rewrites it on every listing."""
    if not _is_staff(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    row = db.get(Tag, tag_id)
    if not row:
        raise HTTPException(status_code=404, detail="برچسب پیدا نشد.")

    if data.name is not None:
        name = tag_service.clean_tag_name(data.name)
        if not name:
            raise HTTPException(status_code=422, detail="نام برچسب خالی است.")
        new_slug = tag_service.tag_slug(name)
        clash = db.query(Tag.id).filter(Tag.slug == new_slug, Tag.id != row.id).first()
        if clash:
            raise HTTPException(status_code=409, detail="برچسب دیگری با همین نام یا نشانی وجود دارد؛ از ادغام استفاده کن.")
        old_names = {row.name, *(row.aliases or [])}
        if tag_service.tag_key(name) != tag_service.tag_key(row.name):
            tag_service.rewrite_listing_tags(db, old_names=old_names, new_name=name)
        row.name = name
        row.slug = new_slug

    if data.aliases is not None:
        cleaned: list[str] = []
        for alias in data.aliases:
            value = tag_service.clean_tag_name(alias)
            if not value or tag_service.tag_slug(value) == row.slug or value in cleaned:
                continue
            cleaned.append(value)
        row.aliases = cleaned[:tag_service.MAX_ALIASES]

    row.updated_at = datetime.now(timezone.utc)
    tag_service.recount_tags(db, [row.name])
    audit(db, user.id, "tag.updated", request, f"tag {row.id}")
    db.commit()
    return {"tag": tag_service.payload(row)}


@router.post("/admin/tags/merge")
def admin_tag_merge(data: TagMergeIn, request: Request,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Merge one tag into another: listings are rewritten, then the source row is removed."""
    if not _is_staff(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    if data.source_id == data.target_id:
        raise HTTPException(status_code=422, detail="یک برچسب را نمی‌شود به خودش ادغام کرد.")
    source = db.get(Tag, data.source_id)
    target = db.get(Tag, data.target_id)
    if not source or not target:
        raise HTTPException(status_code=404, detail="برچسب مبدأ یا مقصد پیدا نشد.")

    old_names = {source.name, *(source.aliases or [])}
    changed = tag_service.rewrite_listing_tags(db, old_names=old_names, new_name=target.name)
    aliases = list(target.aliases or [])
    for value in [source.name, *(source.aliases or [])]:
        if value and value not in aliases and tag_service.tag_key(value) != tag_service.tag_key(target.name):
            aliases.append(value)
    target.aliases = aliases[:tag_service.MAX_ALIASES]
    target.approved = True
    target.updated_at = datetime.now(timezone.utc)
    db.delete(source)
    tag_service.recount_tags(db)
    audit(db, user.id, "tag.merged", request, f"tag {source.id} -> {target.id}; {changed} listings")
    db.commit()
    return {"tag": tag_service.payload(target), "rewritten_listings": changed}

@router.post("/admin/tags/purge")
def admin_tags_purge(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete every tag no listing carries (neither public tags nor pending)."""
    if not _is_staff(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    removed = tag_service.purge_unused(db)
    audit(db, user.id, "tag.purged", request, f"{removed} tags")
    db.commit()
    return {"removed": removed}
