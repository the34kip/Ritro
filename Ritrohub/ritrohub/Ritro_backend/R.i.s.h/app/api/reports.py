"""Broken-download reports: one button per part and one for the whole item.

A visitor (signed in or not) reports a part that will not open, a corrupt file, a wrong
password or a listing whose content is not what it says. Reports are stored in
``listing_reports``, rate limited per address, and only staff read them; staff resolve or
ignore each one in the admin panel.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_token_user, require_scope
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import DownloadListing, ListingReport, User
from app.services.accounts import audit
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CONTENT_ROLES, has_capability
from app.services import xp

router = APIRouter(prefix="/api", tags=["reports"])
STAFF_ROLES = CONTENT_ROLES
REASONS = {"link_dead", "file_corrupt", "password_wrong", "wrong_content", "other"}
REASON_LABELS_FA = {
    "link_dead": "لینک باز نمی‌شود",
    "file_corrupt": "فایل خراب است",
    "password_wrong": "رمز فایل درست نیست",
    "wrong_content": "محتوا با توضیحات نمی‌خواند",
    "other": "دلیل دیگر",
}
DUPLICATE_WINDOW_HOURS = 12


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    part_index: int | None = Field(default=None, ge=1, le=40)
    reason: str = Field(default="link_dead")
    note: str = Field(default="", max_length=500)


class ReportResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: str = Field(pattern=r"^(resolve|ignore)$")
    note: str = Field(default="", max_length=300)


def _is_staff(user: User | None, db=None) -> bool:
    return has_capability(user, "manage_reports", db)


@router.post("/downloads/{slug}/report", status_code=201)
def report_download(slug: str, data: ReportIn, request: Request,
                    user: User | None = Depends(optional_token_user), db: Session = Depends(get_db)):
    """Report one download part (or the item as a whole) as broken."""
    limiter.check(request, bucket="download-report", limit=10, window_seconds=3600)
    require_scope(request, "report")
    reason = (data.reason or "link_dead").strip()
    if reason not in REASONS:
        raise HTTPException(status_code=422, detail="دلیل گزارش معتبر نیست.")
    row = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
    if not row or row.status != "approved":
        raise HTTPException(status_code=404, detail="این دانلود پیدا نشد.")
    if data.part_index is not None and data.part_index > len(row.download_parts or []):
        raise HTTPException(status_code=422, detail="این شمارهٔ پارت وجود ندارد.")

    # The same person reporting the same part again within half a day adds nothing.
    since = datetime.now(timezone.utc) - timedelta(hours=DUPLICATE_WINDOW_HOURS)
    duplicate = (db.query(ListingReport.id)
                   .filter(ListingReport.listing_id == row.id,
                           ListingReport.part_index == data.part_index,
                           ListingReport.reporter_id == (user.id if user else None),
                           ListingReport.status == "open",
                           ListingReport.created_at >= since).first())
    if duplicate:
        return {"ok": True, "duplicate": True, "message": "این گزارش قبلاً ثبت شده و در حال بررسی است."}

    report = ListingReport(listing_id=row.id, part_index=data.part_index, reason=reason,
                           note=(data.note or "").strip()[:500],
                           reporter_id=user.id if user else None, status="open")
    db.add(report)
    if user is not None:
        audit(db, user.id, "download.reported", request, f"listing {row.id}, part {data.part_index or '-'}")
    db.commit()
    return {"ok": True, "duplicate": False, "id": report.id,
            "message": "گزارش ثبت شد؛ تیم بررسی می‌کند."}


@router.get("/admin/reports")
def admin_reports(status: str = "open", q: str = "", page: int = 1,
                  per_page: int = DEFAULT_PER_PAGE, limit: int | None = None,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Broken-link reports, paged on the server; ``q`` searches title, slug and note."""
    if not _is_staff(user, db):
        raise HTTPException(status_code=403,
                            detail="مدیریت گزارش‌ها برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    if limit is not None:
        per_page = limit
    query = db.query(ListingReport)
    if status in {"open", "resolved", "ignored"}:
        query = query.filter(ListingReport.status == status)
    elif status not in {"all", ""}:
        raise HTTPException(status_code=422, detail="Unknown status filter")
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        matching_listings = (db.query(DownloadListing.id)
                             .filter(or_(DownloadListing.title.ilike(like, escape="\\"),
                                         DownloadListing.slug.ilike(like, escape="\\"))))
        query = query.filter(or_(
            ListingReport.note.ilike(like, escape="\\"),
            ListingReport.reason.ilike(like, escape="\\"),
            ListingReport.listing_id.in_(matching_listings),
        ))
    rows, meta = paginate(query.order_by(ListingReport.id.desc()), page, per_page)

    listings = {row.id: row for row in
                db.query(DownloadListing).filter(DownloadListing.id.in_({r.listing_id for r in rows})).all()} if rows else {}
    people = {row.id: (row.display_name or row.username) for row in
              db.query(User).filter(User.id.in_({r.reporter_id for r in rows if r.reporter_id})).all()} if rows else {}
    counts = dict(db.query(ListingReport.status, func.count(ListingReport.id))
                    .group_by(ListingReport.status).all())
    items = []
    for row in rows:
        listing = listings.get(row.listing_id)
        part_label = ""
        if row.part_index and listing:
            parts = listing.download_parts or []
            if 0 < row.part_index <= len(parts):
                part_label = parts[row.part_index - 1].get("label") or f"پارت {row.part_index}"
        items.append({
            "id": row.id,
            "listing_id": row.listing_id,
            "listing_slug": listing.slug if listing else "",
            "listing_title": listing.title if listing else "(حذف‌شده)",
            "part_index": row.part_index,
            "part_label": part_label,
            "reason": row.reason,
            "reason_label": REASON_LABELS_FA.get(row.reason, row.reason),
            "note": row.note,
            "status": row.status,
            "reporter": people.get(row.reporter_id, "مهمان") if row.reporter_id else "مهمان",
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        })
    return {"items": items, "counts": {key: int(value) for key, value in counts.items()},
            "reasons": [{"value": key, "label": label} for key, label in REASON_LABELS_FA.items()],
            **meta}


@router.post("/admin/reports/{report_id}/resolve")
def resolve_report(report_id: int, data: ReportResolveIn, request: Request,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _is_staff(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    row = db.get(ListingReport, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="گزارش پیدا نشد.")
    row.status = "resolved" if data.action == "resolve" else "ignored"
    row.resolved_by_id = user.id
    row.resolved_at = datetime.now(timezone.utc)
    if data.note:
        row.note = (row.note + "\n" if row.note else "") + data.note.strip()[:300]
    awarded = 0
    if data.action == "resolve" and row.reporter_id:
        reporter = db.get(User, row.reporter_id)
        if reporter is not None:
            awarded = xp.award(db, reporter, "report_reviewed", "report", row.id)
    audit(db, user.id, f"report.{row.status}", request, f"report {row.id}")
    db.commit()
    return {"ok": True, "id": row.id, "status": row.status, "xp_awarded": awarded}
