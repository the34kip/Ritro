"""Companies / publishers: public listing pages and the panel's small registry."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user
from app.db.session import get_db
from app.models import Company, DownloadListing, User
from app.services import companies as company_service
from app.services import editions as edition_service
from app.services import game_links
from app.services.accounts import audit
from app.services.downloads import DownloadValidationError, validate_image_ref, validate_site_url
from app.services.roles import has_capability
from app.services.sources import clients_lists, source_map, sources_lists

router = APIRouter(prefix="/api", tags=["companies"])


class CompanyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    name_en: str = Field(default="", max_length=80)
    logo: str = Field(default="", max_length=1024)
    url: str = Field(default="", max_length=1024)


class CompanyUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=80)
    name_en: str | None = Field(default=None, max_length=80)
    logo: str | None = Field(default=None, max_length=1024)
    url: str | None = Field(default=None, max_length=1024)


def _clean_optional_url(value: str | None) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return validate_site_url(text, field="url")
    except DownloadValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from None


def _clean_optional_logo(value: str | None) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        clean = validate_image_ref(text, field="logo")
    except DownloadValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from None
    # Release 75: an external logo URL is mirrored to this server as WebP (local path passes
    # through, a failed download keeps the original URL).
    from app.services import image_mirror
    return image_mirror.mirror_optional(clean)


def _listing_cards(db: Session, rows: list[DownloadListing], user: User | None) -> list[dict]:
    """The same card payload /api/downloads hands out, so the company page rows match."""
    from app.api import downloads as downloads_api

    registry = source_map(db)
    page_ids = [row.id for row in rows]
    favourites = downloads_api._favourite_ids(db, user, page_ids)
    my_ratings = downloads_api.rating_service.mine_many(db, user.id if user else None, page_ids)
    sources = sources_lists(db, page_ids, registry)
    clients = clients_lists(db, page_ids, registry)
    summaries = edition_service.summary_map(db, page_ids)
    games = game_links.game_map(db, rows)
    company_map = downloads_api._company_map(db, rows)
    return [downloads_api._payload(row, full=False, registry=registry,
                                   favourite=row.id in favourites,
                                   my_rating=my_ratings.get(row.id, 0),
                                   sources=sources.get(row.id), clients=clients.get(row.id),
                                   summary=summaries.get(row.id),
                                   related_game=games.get(row.id),
                                   company=company_map.get(row.id))
            for row in rows]


@router.get("/companies")
def list_companies(q: str = "", limit: int = 120, db: Session = Depends(get_db)):
    """Every company with its published-listing count, plus names for the form datalist."""
    limit = max(1, min(int(limit or 120), 2000))
    query = db.query(Company)
    needle = str(q or "").strip()[:80]
    if needle:
        like = f"%{needle}%"
        query = query.filter(or_(Company.name.ilike(like), Company.name_en.ilike(like), Company.slug.ilike(like)))
    rows = query.order_by(Company.name.asc()).limit(limit).all()
    counts = dict(db.query(DownloadListing.company_id, func.count(DownloadListing.id))
                    .filter(DownloadListing.status == "approved", DownloadListing.company_id.isnot(None))
                    .group_by(DownloadListing.company_id).all())
    return {"items": [company_service.public_company(row, listing_count=counts.get(row.id, 0))
                      for row in rows]}


@router.get("/companies/{slug}")
def get_company(slug: str, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """One company and every published listing of it, in the directory's own card shape."""
    wanted = str(slug or "").strip()
    row = db.query(Company).filter(Company.slug == wanted).first()
    if row is None:
        row = db.query(Company).filter(Company.slug == company_service.company_slug(wanted)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="این شرکت پیدا نشد.")
    query = (db.query(DownloadListing)
               .filter(DownloadListing.status == "approved", DownloadListing.company_id == row.id)
               .order_by(DownloadListing.published_at.desc().nullslast(), DownloadListing.id.desc()))
    total = query.count()
    rows = query.limit(120).all()
    return {"company": company_service.public_company(row, listing_count=total),
            "listings": _listing_cards(db, rows, user),
            "total": int(total)}


# --- admin registry ---------------------------------------------------------------------

def _require_publish(user: User, db: Session) -> None:
    if not has_capability(user, "publish_listings", db):
        raise HTTPException(status_code=403,
                            detail="مدیریت شرکت‌ها برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")


@router.get("/admin/companies")
def admin_companies(q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_publish(user, db)
    query = db.query(Company)
    needle = str(q or "").strip()[:80]
    if needle:
        like = f"%{needle}%"
        query = query.filter(or_(Company.name.ilike(like), Company.name_en.ilike(like), Company.slug.ilike(like)))
    rows = query.order_by(Company.name.asc()).limit(500).all()
    counts = dict(db.query(DownloadListing.company_id, func.count(DownloadListing.id))
                    .filter(DownloadListing.company_id.isnot(None))
                    .group_by(DownloadListing.company_id).all())
    return {"items": [company_service.public_company(row, listing_count=counts.get(row.id, 0))
                      for row in rows]}


@router.post("/admin/companies", status_code=201)
def create_company(data: CompanyIn, request: Request,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_publish(user, db)
    existing = company_service.find_by_name(db, data.name)
    if existing is not None:
        raise HTTPException(status_code=409, detail="شرکتی با همین اسم از قبل ثبت شده؛ می‌تونی ویرایشش کنی.")
    logo = _clean_optional_logo(data.logo)
    url = _clean_optional_url(data.url)
    row = Company(
        slug=company_service.unique_slug(db, data.name),
        name=data.name.strip()[:80],
        name_en=(data.name_en.strip()[:80] or None),
        logo=logo, url=url,
    )
    db.add(row)
    db.flush()
    audit(db, user.id, "company.created", request, f"company {row.id} «{row.name}»")
    db.commit()
    db.refresh(row)
    return {"company": company_service.public_company(row, listing_count=0),
            "message": "شرکت ثبت شد."}


@router.patch("/admin/companies/{company_id}")
def update_company(company_id: int, data: CompanyUpdateIn, request: Request,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_publish(user, db)
    row = db.get(Company, company_id)
    if row is None:
        raise HTTPException(status_code=404, detail="این شرکت پیدا نشد.")
    sent = data.model_fields_set
    if "name" in sent and data.name is not None:
        other = company_service.find_by_name(db, data.name)
        if other is not None and other.id != row.id:
            raise HTTPException(status_code=409, detail="شرکتی با همین اسم از قبل ثبت شده.")
        row.name = data.name.strip()[:80]
        row.slug = company_service.unique_slug(db, row.name, exclude_id=row.id)
    if "name_en" in sent:
        row.name_en = ((data.name_en or "").strip()[:80] or None)
    if "logo" in sent:
        row.logo = _clean_optional_logo(data.logo)
    if "url" in sent:
        row.url = _clean_optional_url(data.url)
    for listing in db.query(DownloadListing).filter(DownloadListing.company_id == row.id).all():
        items = [dict(item) for item in (listing.companies or []) if isinstance(item, dict)]
        if items:
            items[0] = {"name": row.name, "logo": row.logo or ""}
        else:
            items = [{"name": row.name, "logo": row.logo or ""}]
        listing.companies = items
    audit(db, user.id, "company.updated", request, f"company {row.id}")
    db.commit()
    db.refresh(row)
    count = db.query(func.count(DownloadListing.id)).filter(DownloadListing.company_id == row.id).scalar() or 0
    return {"company": company_service.public_company(row, listing_count=int(count)),
            "message": "شرکت ویرایش شد."}


@router.delete("/admin/companies/{company_id}")
def delete_company(company_id: int, request: Request,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_publish(user, db)
    row = db.get(Company, company_id)
    if row is None:
        raise HTTPException(status_code=404, detail="این شرکت پیدا نشد.")
    in_use = db.query(func.count(DownloadListing.id)).filter(DownloadListing.company_id == row.id).scalar() or 0
    if in_use:
        raise HTTPException(status_code=409,
                            detail=f"این شرکت روی {int(in_use)} مطلب استفاده شده؛ اول از مطلب‌ها برش دار بعد حذفش کن.")
    audit(db, user.id, "company.deleted", request, f"company {row.id} «{row.name}»")
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted": company_id}
