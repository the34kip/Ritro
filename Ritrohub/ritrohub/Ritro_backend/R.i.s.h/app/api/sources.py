"""The registry API: source sites and client/platform logos, one list with two kinds.

Reading the active **sources** is public (the footer needs it on every page) and returns
only ``kind='source'`` rows, so a Steam logo never shows up in the footer. Reading the
clients is not public: a listing carries the ones it uses in its own payload.

Creating, editing, reordering and deactivating belong to staff — content_admin, admin or
owner — in the admin panel. A row is never deleted silently: its links are removed by the
foreign key, and the listings themselves keep their own legacy text.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import DownloadListing, ListingClient, ListingSource, SourceSite, User
from app.services.accounts import audit
from app.services.downloads import DownloadValidationError, validate_image_ref, validate_site_url
from app.services.editions import PLATFORMS, PLATFORM_LABELS_FA, normalize_platform
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CONTENT_ROLES, has_capability
from app.services.sources import (
    KIND_CLIENT,
    KIND_SOURCE,
    KINDS,
    active_sources,
    admin_payload,
    all_sources,
    public_payload,
    seed_platform_clients,
)

router = APIRouter(prefix="/api", tags=["sources"])


class SourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(default="", max_length=1024)
    logo: str = Field(default="", max_length=1024)
    # 'source' (a download site) or 'client' (a launcher, store or platform).
    kind: str = Field(default=KIND_SOURCE, max_length=16)
    # Only for a client: which edition platform its logo opens. Empty on a source.
    platform: str = Field(default="", max_length=16)
    sort_order: int | None = None
    is_active: bool | None = None


class SourcePatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=2, max_length=120)
    url: str | None = Field(default=None, max_length=1024)
    logo: str | None = Field(default=None, max_length=1024)
    kind: str | None = Field(default=None, max_length=16)
    platform: str | None = Field(default=None, max_length=16)
    sort_order: int | None = None
    is_active: bool | None = None


class SourceReorderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[int] = Field(min_length=1, max_length=200)


def _is_content(user: User, db=None) -> bool:
    return has_capability(user, "manage_sources", db)


def _clean_name(value: str) -> str:
    name = " ".join(str(value or "").split())
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="نام باید حداقل ۲ کاراکتر باشد.")
    return name[:120]


def _clean_url(value: str) -> str:
    if not str(value or "").strip():
        return ""
    try:
        return validate_site_url(value, field="url")
    except DownloadValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from None


def _clean_logo(value: str) -> str:
    if not str(value or "").strip():
        return ""
    try:
        clean = validate_image_ref(value, field="logo")
    except DownloadValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from None
    # Release 75: an external logo URL is copied onto this server as WebP (image_mirror);
    # a local path passes through, and a failed download keeps the original URL.
    from app.services import image_mirror
    return image_mirror.mirror_optional(clean)


def _clean_kind(value: str | None) -> str:
    kind = str(value or KIND_SOURCE).strip().lower()
    if kind not in KINDS:
        raise HTTPException(status_code=422, detail="نوع ردیف باید source یا client باشد.")
    return kind


def _clean_platform(value: str | None, kind: str) -> str:
    """A client row names the platform whose editions its logo opens; a source row doesn't."""
    if kind != KIND_CLIENT:
        return ""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return normalize_platform(text)
    except DownloadValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from None


def _usage_counts(db: Session) -> tuple[dict[int, int], dict[int, int]]:
    as_source = dict(db.query(ListingSource.source_id, func.count(ListingSource.id))
                       .group_by(ListingSource.source_id).all())
    as_client = dict(db.query(ListingClient.source_id, func.count(ListingClient.id))
                       .group_by(ListingClient.source_id).all())
    return as_source, as_client


@router.get("/sources")
def list_public_sources(db: Session = Depends(get_db)):
    """The footer's list: active rows of kind 'source' only, with how many listings use them."""
    rows = active_sources(db, kind=KIND_SOURCE)
    counts, _clients = _usage_counts(db)
    legacy = dict(db.query(DownloadListing.source_site_name, func.count(DownloadListing.id))
                    .filter(DownloadListing.status == "approved")
                    .group_by(DownloadListing.source_site_name).all())
    items = []
    for row in rows:
        payload = public_payload(row)
        payload["listings"] = int(counts.get(row.id, 0)) + int(legacy.get(row.name, 0))
        items.append(payload)
    return {"items": items}


@router.get("/admin/sources")
def list_admin_sources(kind: str = "", q: str = "", page: int = 1,
                       per_page: int = DEFAULT_PER_PAGE,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The panel's one list, paged on the server and filtered by ``kind`` and ``q``."""
    if not _is_content(user, db):
        raise HTTPException(status_code=403,
                            detail="مدیریت منابع برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    wanted = str(kind or "").strip().lower()
    base = db.query(SourceSite)
    if wanted in KINDS:
        base = base.filter(SourceSite.kind == wanted)
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        base = base.filter(or_(SourceSite.name.ilike(like, escape="\\"),
                               SourceSite.url.ilike(like, escape="\\")))
    rows, meta = paginate(base.order_by(SourceSite.sort_order.asc(), SourceSite.name.asc()),
                          page, per_page)
    as_source, as_client = _usage_counts(db)
    items = []
    for row in rows:
        payload = admin_payload(row)
        payload["listings"] = int((as_client if payload["kind"] == KIND_CLIENT else as_source).get(row.id, 0))
        items.append(payload)
    total_by_kind = dict(db.query(SourceSite.kind, func.count(SourceSite.id))
                           .group_by(SourceSite.kind).all())
    return {"items": items,
            "kinds": [{"value": KIND_SOURCE, "label": "منابع"},
                      {"value": KIND_CLIENT, "label": "کلاینت‌ها"}],
            "platforms": [{"value": value, "label": PLATFORM_LABELS_FA.get(value, value)} for value in PLATFORMS],
            "kind_counts": {"all": int(sum(total_by_kind.values())),
                            "source": int(total_by_kind.get(KIND_SOURCE, 0)),
                            "client": int(total_by_kind.get(KIND_CLIENT, 0))},
            "active_on_page": sum(1 for item in items if item.get("is_active")),
            **meta}


@router.post("/admin/sources", status_code=201)
def create_source(data: SourceIn, request: Request,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _is_content(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    name = _clean_name(data.name)
    kind = _clean_kind(data.kind)
    if db.query(SourceSite.id).filter(func.lower(SourceSite.name) == name.lower()).first():
        raise HTTPException(status_code=409, detail="این نام قبلاً در همین فهرست ثبت شده است.")
    next_order = (db.query(func.max(SourceSite.sort_order)).scalar() or 0) + 1
    row = SourceSite(name=name, url=_clean_url(data.url), logo=_clean_logo(data.logo), kind=kind,
                     platform=_clean_platform(data.platform, kind),
                     sort_order=data.sort_order if data.sort_order is not None else next_order,
                     is_active=True if data.is_active is None else data.is_active)
    db.add(row)
    db.flush()
    audit(db, user.id, f"{kind}.created", request, f"registry row {row.id}")
    db.commit()
    db.refresh(row)
    return {"source": admin_payload(row)}


@router.post("/admin/sources/seed-clients")
def seed_clients(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add the well-known platform rows that are missing — names and platform only.

    Idempotent, and safe to press twice: an existing name (whatever logo or link the owner
    put on it) is never touched. No logo and no url is invented here.
    """
    if not _is_content(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    created = seed_platform_clients(db)
    audit(db, user.id, "client.seeded", request, f"created {created}")
    db.commit()
    return {"ok": True, "created": created}


@router.patch("/admin/sources/{source_id}")
def update_source(source_id: int, data: SourcePatchIn, request: Request,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _is_content(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    row = db.get(SourceSite, source_id)
    if not row:
        raise HTTPException(status_code=404, detail="ردیف پیدا نشد.")
    if data.name is not None:
        name = _clean_name(data.name)
        clash = (db.query(SourceSite.id)
                   .filter(func.lower(SourceSite.name) == name.lower(), SourceSite.id != row.id).first())
        if clash:
            raise HTTPException(status_code=409, detail="این نام قبلاً در همین فهرست ثبت شده است.")
        row.name = name
    if data.url is not None:
        row.url = _clean_url(data.url)
    if data.logo is not None:
        row.logo = _clean_logo(data.logo)
    if data.kind is not None:
        row.kind = _clean_kind(data.kind)
    if data.platform is not None or data.kind is not None:
        row.platform = _clean_platform(data.platform if data.platform is not None else row.platform,
                                       row.kind or KIND_SOURCE)
    if data.sort_order is not None:
        row.sort_order = data.sort_order
    if data.is_active is not None:
        row.is_active = data.is_active
    row.updated_at = datetime.now(timezone.utc)
    audit(db, user.id, "registry.updated", request, f"row {row.id}")
    db.commit()
    db.refresh(row)
    return {"source": admin_payload(row)}


@router.post("/admin/sources/reorder")
def reorder_sources(data: SourceReorderIn, request: Request,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _is_content(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    rows = {row.id: row for row in db.query(SourceSite).filter(SourceSite.id.in_(data.ids)).all()}
    for index, source_id in enumerate(data.ids, start=1):
        row = rows.get(int(source_id))
        if row:
            row.sort_order = index
    audit(db, user.id, "registry.reordered", request, f"{len(data.ids)} rows")
    db.commit()
    return {"items": [admin_payload(row) for row in all_sources(db)]}


@router.delete("/admin/sources/{source_id}")
def delete_source(source_id: int, request: Request,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Remove a registry row; its links go with it, the listings themselves stay.

    A listing that pointed here keeps rendering: its own stored name/link/logo is the
    fallback, and a listing with other registry sources keeps those.
    """
    if not _is_content(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    row = db.get(SourceSite, source_id)
    if not row:
        raise HTTPException(status_code=404, detail="ردیف پیدا نشد.")
    detached = (db.query(DownloadListing)
                  .filter(DownloadListing.source_id == row.id)
                  .update({"source_id": None}, synchronize_session=False))
    unlinked = (db.query(ListingSource).filter(ListingSource.source_id == row.id)
                  .delete(synchronize_session=False))
    unlinked += (db.query(ListingClient).filter(ListingClient.source_id == row.id)
                   .delete(synchronize_session=False))
    db.delete(row)
    audit(db, user.id, "registry.deleted", request, f"row {source_id}; detached {detached}; unlinked {unlinked}")
    db.commit()
    return {"ok": True, "detached_listings": int(detached), "unlinked": int(unlinked)}
