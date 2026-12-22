"""User content submissions («ارسال مطلب», release 29).

The owner's ask: «اینارو تو پنل اضافه کن و هرکی که محتوا بذاره امتیاز برای لول میگیره».

A signed-in visitor proposes content at /submit: kind (game / mod / localization / tool),
title, download link(s) under the same URL rules as listings, source name/url, a short
description and optional image links.  The row lands in ``content_submissions`` with status
``pending`` and is read in the panel at /admin/submissions.  Staff approve it (which creates
a draft listing and awards +25 XP once, kind ``content_submission``, ref_type
``submission``) or reject it with a Persian note.

Release 105: «ارسال مطلب» is free for everyone.  There is no price choice and no payment
step any more; every new row is stored as pricing «free» / payment_status «free».  The old
checks columns stay in the table for the rows that already exist.

Every admin route asks the same capability as the listing review queue
(``moderate_listings``), so the owner keeps control over it in the capability matrix.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import current_user, field_error, require_scope, token_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import ContentSubmission, DownloadListing, SubmissionUpload, User, XpEvent
from app.services import patches as patch_service
from app.services import urls as site_urls
from app.services import xp
from app.services import image_mirror
from app.services import ai_check
from app.services import upload_scan
from app.services.accounts import audit
from app.services.downloads import (
    KIND_LABELS_FA,
    DownloadValidationError,
    clean_text,
    normalize_images,
    normalize_kind,
    normalize_parts,
    unique_slug,
    validate_url,
)
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CAPABILITY_DENIED_FA, has_capability

router = APIRouter(prefix="/api", tags=["submissions"])

SUBMISSION_KINDS = ("game", "mod", "localization", "tool")
STATUSES = ("pending", "approved", "rejected")

STATUS_LABELS_FA = {
    "pending": "در انتظار بررسی",
    "approved": "تأییدشده",
    "rejected": "ردشده",
}
XP_REWARD = xp.RULES["content_submission"]
UPLOAD_VERDICT_LABELS_FA = {
    upload_scan.VERDICT_CLEAN: "سالم",
    upload_scan.VERDICT_SUSPICIOUS: "مشکوک",
    upload_scan.VERDICT_INFECTED: "آلوده",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _require_moderator(actor: User, db: Session) -> None:
    if not has_capability(actor, "moderate_listings", db):
        raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)


class SubmissionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: str = Field(default="mod", max_length=24)
    title: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=4000)
    links: list[str] = Field(default_factory=list)
    source_name: str = Field(default="", max_length=120)
    source_url: str = Field(default="", max_length=1024)
    images: list[str] = Field(default_factory=list, max_length=6)
    # Release 105: free for everyone — a cached older form may still send these two fields;
    # they are accepted and ignored, never stored.
    pricing: str = Field(default="", max_length=32)
    pricing_note: str = Field(default="", max_length=500)
    # Release 108: the AI disclosure checkboxes of the submit form. The first one («تصاویر/UI
    # این پروژه با هوش مصنوعی ساخته شده») puts the badge on the listing; the second («کد با
    # AI») is optional and only tells the admin that AI helped write the code (allowed).
    ai_declared: bool = False
    ai_code_declared: bool = False
    # Release 108: a clean quarantined upload to attach as the download file.
    upload_id: int | None = None


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(default="", max_length=500)


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(default="", max_length=500)


def normalize_submission(data: dict, *, allow_no_links: bool = False) -> dict:
    """Validate one submission with the listing's own rules; raises DownloadValidationError.

    Pure Python (no database), so the form rules are unit-testable on their own.
    """
    kind = normalize_kind(data.get("kind"))
    if kind not in SUBMISSION_KINDS:
        raise DownloadValidationError(
            "kind", "نوع باید بازی، مود، فارسی‌ساز یا ابزار باشد.")
    title = clean_text(data.get("title"), field="title", min_length=3, max_length=120)
    description = clean_text(data.get("description"), field="description",
                             min_length=10, max_length=4000, multiline=True)
    raw_links = data.get("links") or []
    if isinstance(raw_links, str):
        raw_links = [line for line in raw_links.splitlines() if line.strip()]
    if not isinstance(raw_links, list):
        raise DownloadValidationError("links", "لینک‌های دانلود باید فهرست باشند.")
    parts = normalize_parts([str(item or "").strip() for item in raw_links],
                            required=not allow_no_links)
    source_name = clean_text(data.get("source_name"), field="source_name",
                             max_length=120)
    if len(source_name) < 2:
        raise DownloadValidationError("source_name", "نام منبع را وارد کن.")
    source_url_raw = str(data.get("source_url") or "").strip()
    source_url = (validate_url(source_url_raw, field="source_url", allow_home=True)
                  if source_url_raw else "")
    images = normalize_images(data.get("images") or [])
    return {
        "kind": kind,
        "title": title,
        "description": description,
        "download_parts": parts,
        "source_name": source_name,
        "source_url": source_url,
        "images": images,
        "ai_declared": bool(data.get("ai_declared")),
        "ai_code_declared": bool(data.get("ai_code_declared")),
    }


def _upload_payload(upload: SubmissionUpload) -> dict:
    return {
        "id": upload.id,
        "original_name": upload.original_name or "",
        "size_bytes": int(upload.size_bytes or 0),
        "sha256": upload.sha256 or "",
        "verdict": upload.verdict,
        "verdict_label": UPLOAD_VERDICT_LABELS_FA.get(upload.verdict, upload.verdict),
        "reasons": list(upload.reasons or []),
        "released_path": upload.released_path or "",
        "created_at": _iso(upload.created_at),
    }


def _submission_payload(row: ContentSubmission, user: User | None = None,
                        listing: DownloadListing | None = None,
                        *, xp_awarded: bool = False,
                        reviewer: User | None = None,
                        uploads: list[SubmissionUpload] | None = None) -> dict:
    submitter_name = ""
    submitter_username = ""
    public_id = ""
    if user is not None:
        submitter_name = user.display_name or user.username
        submitter_username = user.username
        public_id = user.public_id or ""
    return {
        "id": row.id,
        "kind": row.kind,
        "kind_label": KIND_LABELS_FA.get(row.kind, row.kind),
        "title": row.title,
        "description": row.description or "",
        "download_parts": list(row.download_parts or []),
        "links": [str((part or {}).get("url") or "") for part in (row.download_parts or [])],
        "source_name": row.source_name or "",
        "source_url": row.source_url or "",
        "images": list(row.images or []),
        "uploads": [_upload_payload(item) for item in (uploads or [])],
        "status": row.status,
        "status_label": STATUS_LABELS_FA.get(row.status, row.status),
        "admin_note": row.admin_note or "",
        "listing_id": row.listing_id,
        "listing_url": site_urls.listing_path(listing) if listing is not None else "",
        "listing_title": listing.title if listing is not None else "",
        "submitter": {
            "id": row.user_id,
            "username": submitter_username,
            "display_name": submitter_name,
            "public_id": public_id,
        },
        "submitter_name": submitter_name,
        "submitter_username": submitter_username,
        "submitter_public_id": public_id,
        "reviewed_by": (reviewer.display_name or reviewer.username) if reviewer else "",
        "xp_awarded": bool(xp_awarded),
        "xp_reward": XP_REWARD,
        # Release 108: AI-made content flag — the submitter's own tick and the automatic
        # checker's result, with the Persian reasons the panel lists.
        "ai_declared": bool(getattr(row, "ai_declared", False)),
        "ai_code_declared": bool(getattr(row, "ai_code_declared", False)),
        "ai_detected": bool(getattr(row, "ai_detected", False)),
        "ai_made": bool(getattr(row, "ai_declared", False) or getattr(row, "ai_detected", False)),
        "ai_reasons": list(getattr(row, "ai_reasons", None) or []),
        "ai_checked_at": _iso(getattr(row, "ai_checked_at", None)),
        "created_at": _iso(row.created_at),
        "reviewed_at": _iso(row.reviewed_at),
    }


# --- the visitor's side (/submit) ------------------------------------------------------

@router.post("/submissions", status_code=201)
def create_submission(data: SubmissionIn, request: Request,
                      user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Store one «ارسال مطلب» (signed-in only) with status pending."""
    require_scope(request, "comment")
    limiter.check(request, bucket="content-submission", limit=10, window_seconds=3600)
    upload: SubmissionUpload | None = None
    if data.upload_id is not None:
        upload = db.get(SubmissionUpload, int(data.upload_id))
        if upload is None or upload.user_id != user.id:
            raise field_error("upload_id", "فایل پیوست پیدا نشد؛ دوباره بارگذاری کن.")
        if upload.submission_id is not None:
            raise field_error("upload_id", "این فایل قبلاً به یه ارسال دیگه وصل شده.")
        if upload.verdict != upload_scan.VERDICT_CLEAN:
            raise field_error("upload_id", "فایل پیوست از بررسی امنیتی نگذشته و قبول نمی‌شه.")
    try:
        clean = normalize_submission(data.model_dump(), allow_no_links=upload is not None)
    except DownloadValidationError as exc:
        raise field_error(exc.field, exc.message) from None
    try:
        clean["images"] = image_mirror.validate_and_mirror_images(clean["images"])
    except ValueError as exc:
        raise field_error("images", str(exc)) from None
    row = ContentSubmission(
        user_id=user.id,
        kind=clean["kind"],
        title=clean["title"],
        description=clean["description"],
        download_parts=clean["download_parts"],
        source_name=clean["source_name"],
        source_url=clean["source_url"],
        images=clean["images"],
        pricing="free",
        pricing_note="",
        payment_status="free",
        status="pending",
    )
    db.add(row)
    db.flush()
    if upload is not None:
        upload.submission_id = row.id
    audit(db, user.id, "submission.created", request,
          f"submission {row.id}; kind {row.kind}")
    db.commit()
    return {
        "ok": True,
        "id": row.id,
        "status": row.status,
        "xp_reward": XP_REWARD,
        "message": ("مطلبت ثبت شد و رفت برای بررسی. هر وقت تأیید بشه، "
                    f"{XP_REWARD} امتیاز به لولت اضافه می‌شه."),
    }


@router.get("/submissions/mine")
def my_submissions(request: Request, user: User = Depends(token_user),
                   db: Session = Depends(get_db)):
    """The signed-in account's own submissions, newest first."""
    require_scope(request, "read")
    rows = (db.query(ContentSubmission)
              .filter(ContentSubmission.user_id == user.id)
              .order_by(ContentSubmission.id.desc()).limit(50).all())
    listing_ids = {row.listing_id for row in rows if row.listing_id}
    listings = ({row.id: row for row in
                 db.query(DownloadListing).filter(DownloadListing.id.in_(listing_ids)).all()}
                if listing_ids else {})
    row_ids = [row.id for row in rows]
    uploads_by_submission: dict[int, list[SubmissionUpload]] = {}
    if row_ids:
        for upload in (db.query(SubmissionUpload)
                         .filter(SubmissionUpload.submission_id.in_(row_ids))
                         .order_by(SubmissionUpload.id).all()):
            uploads_by_submission.setdefault(upload.submission_id, []).append(upload)
    awarded_ids = {int(value) for (value,) in
                   db.query(XpEvent.ref_id)
                     .filter(XpEvent.user_id == user.id,
                             XpEvent.kind == "content_submission",
                             XpEvent.ref_type == "submission").all()
                   if value is not None}
    return {
        "items": [
            _submission_payload(row, user=user, listing=listings.get(row.listing_id),
                                xp_awarded=row.id in awarded_ids,
                                uploads=uploads_by_submission.get(row.id))
            for row in rows
        ],
        "xp_reward": XP_REWARD,
    }


# --- the panel's side (/admin/submissions) ---------------------------------------------

@router.get("/admin/submissions")
def admin_submissions(status: str = "pending", q: str = "",
                      page: int = 1, per_page: int = DEFAULT_PER_PAGE,
                      limit: int | None = None,
                      actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The submissions queue, paged on the server, with full fields and links."""
    _require_moderator(actor, db)
    if limit is not None:
        per_page = limit
    query = db.query(ContentSubmission)
    wanted = (status or "").strip()
    if wanted in STATUSES:
        query = query.filter(ContentSubmission.status == wanted)
    elif wanted not in {"all", ""}:
        raise HTTPException(status_code=422, detail="وضعیت درخواستی معتبر نیست.")
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        matching_users = (db.query(User.id)
                          .filter(or_(User.display_name.ilike(like, escape="\\"),
                                      User.username.ilike(like, escape="\\"))))
        query = query.filter(or_(
            ContentSubmission.title.ilike(like, escape="\\"),
            ContentSubmission.description.ilike(like, escape="\\"),
            ContentSubmission.source_name.ilike(like, escape="\\"),
            ContentSubmission.user_id.in_(matching_users),
        ))
    rows, meta = paginate(query.order_by(ContentSubmission.id.desc()), page, per_page)
    user_ids = {row.user_id for row in rows} | {row.reviewed_by_id for row in rows if row.reviewed_by_id}
    people = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    listing_ids = {row.listing_id for row in rows if row.listing_id}
    listings = ({row.id: row for row in
                 db.query(DownloadListing).filter(DownloadListing.id.in_(listing_ids)).all()}
                if listing_ids else {})
    page_ids = [row.id for row in rows]
    uploads_by_submission: dict[int, list[SubmissionUpload]] = {}
    if page_ids:
        for upload in (db.query(SubmissionUpload)
                         .filter(SubmissionUpload.submission_id.in_(page_ids))
                         .order_by(SubmissionUpload.id).all()):
            uploads_by_submission.setdefault(upload.submission_id, []).append(upload)
    awarded_ids: set[int] = set()
    if page_ids:
        awarded_ids = {int(value) for (value,) in
                       db.query(XpEvent.ref_id)
                         .filter(XpEvent.kind == "content_submission",
                                 XpEvent.ref_type == "submission",
                                 XpEvent.ref_id.in_(page_ids)).all()
                       if value is not None}
    counts = {
        "all": db.query(func.count(ContentSubmission.id)).scalar() or 0,
        "pending": db.query(func.count(ContentSubmission.id))
                     .filter(ContentSubmission.status == "pending").scalar() or 0,
        "approved": db.query(func.count(ContentSubmission.id))
                      .filter(ContentSubmission.status == "approved").scalar() or 0,
        "rejected": db.query(func.count(ContentSubmission.id))
                      .filter(ContentSubmission.status == "rejected").scalar() or 0,
    }
    items = [
        _submission_payload(row,
                            user=people.get(row.user_id),
                            listing=listings.get(row.listing_id),
                            xp_awarded=row.id in awarded_ids,
                            reviewer=people.get(row.reviewed_by_id),
                            uploads=uploads_by_submission.get(row.id))
        for row in rows
    ]
    return {"items": items, "counts": counts, **meta}


@router.post("/admin/submissions/{submission_id}/approve")
def approve_submission(submission_id: int, data: ApproveIn, request: Request,
                       actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Approve one submission: create a draft listing from it and award +25 XP once."""
    _require_moderator(actor, db)
    sub = db.get(ContentSubmission, int(submission_id))
    if not sub:
        raise HTTPException(status_code=404, detail="این ارسال پیدا نشد.")
    if sub.status != "pending":
        raise HTTPException(status_code=409,
                            detail="این مورد قبلاً بررسی شده است.")
    parts = list(sub.download_parts or [])
    uploads = (db.query(SubmissionUpload)
                 .filter(SubmissionUpload.submission_id == sub.id)
                 .order_by(SubmissionUpload.id).all())
    for upload in uploads:
        if upload.verdict != upload_scan.VERDICT_CLEAN:
            raise HTTPException(status_code=409,
                                detail="فایل پیوست این ارسال از بررسی امنیتی نگذشته و اجازهٔ انتشار نداره.")
    for upload in uploads:
        if upload.released_path:
            url = upload.released_path
        else:
            try:
                url = upload_scan.release_clean_upload(
                    stored_name=upload.stored_name,
                    original_name=upload.original_name,
                    sha256=upload.sha256,
                    verdict=upload.verdict,
                )
            except upload_scan.UploadReleaseError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from None
            upload.released_path = url
        label = " ".join(str(upload.original_name or "").split())[:60] or "فایل آپلودشده"
        parts.append({"label": label, "url": url})
    submitter = db.get(User, sub.user_id)
    submitter_name = ((submitter.display_name or submitter.username) if submitter else "")[:80]
    description = (sub.description or "").strip()
    now = _now()
    listing = DownloadListing(
        slug=unique_slug(db, DownloadListing, sub.title),
        title=sub.title,
        kind=sub.kind,
        summary=description[:240],
        description=description[:600],
        body=description,
        source_site_name=sub.source_name or "",
        source_site_url=sub.source_url or "",
        # release 46: the submitter's external images are copied onto this server.
        images=image_mirror.validate_and_mirror_images(list(sub.images or [])),
        download_parts=parts,
        contributor_id=sub.user_id,
        contributor_name=submitter_name,
        status="pending",
        moderation_note="",
        created_at=now,
        updated_at=now,
        ai_declared=bool(getattr(sub, "ai_declared", False)),
    )
    db.add(listing)
    db.flush()
    # Release 108: run the AI-signature check on the listing's own (mirrored) images again
    # and keep the submitter's declared tick; the submitter's detection is kept if the
    # re-check finds nothing, so a remote-only signal is not lost.
    try:
        result = ai_check.apply_to_listing(listing, fetch_remote=True)
        if getattr(sub, "ai_detected", False) and not listing.ai_detected:
            listing.ai_detected = True
            listing.ai_reasons = list(sub.ai_reasons or [])
    except Exception:                                   # noqa: BLE001 - never block an approval
        listing.ai_detected = bool(getattr(sub, "ai_detected", False))
        listing.ai_reasons = list(getattr(sub, "ai_reasons", None) or [])
    patch_service.recount(db, listing)

    sub.status = "approved"
    sub.listing_id = listing.id
    sub.reviewed_by_id = actor.id
    sub.reviewed_at = now
    if data.note:
        sub.admin_note = data.note.strip()[:500]
    awarded = xp.award(db, submitter, "content_submission", "submission", sub.id) if submitter else 0
    audit(db, actor.id, "submission.approved", request,
          f"submission {sub.id}; listing {listing.id}; xp {awarded}")
    db.commit()
    db.refresh(sub)
    db.refresh(listing)
    message = "تأیید شد و یه پیش‌نویس مطلب از روش ساخته شد."
    if awarded:
        message += f" {awarded} امتیاز به لول فرستنده اضافه شد."
    return {
        "ok": True,
        "id": sub.id,
        "status": sub.status,
        "listing_id": listing.id,
        "listing_url": site_urls.listing_path(listing),
        "xp_awarded": awarded,
        "message": message,
        "submission": _submission_payload(sub, user=submitter, listing=listing,
                                          xp_awarded=bool(awarded), reviewer=actor,
                                          uploads=uploads),
    }


@router.post("/admin/submissions/{submission_id}/ai-check")
def check_submission_ai(submission_id: int, request: Request,
                        actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Release 108: re-run the AI-signature check on one submission and return the result."""
    _require_moderator(actor, db)
    sub = db.get(ContentSubmission, int(submission_id))
    if not sub:
        raise HTTPException(status_code=404, detail="این ارسال پیدا نشد.")
    try:
        result = ai_check.apply_to_submission(sub, fetch_remote=True)
    except Exception:                                   # noqa: BLE001
        result = {"detected": False, "reasons": [], "images_checked": 0, "images_failed": 0}
    audit(db, actor.id, "submission.ai_check", request,
          f"submission {sub.id}; detected={1 if sub.ai_detected else 0}")
    db.commit()
    db.refresh(sub)
    submitter = db.get(User, sub.user_id)
    return {
        "ok": True,
        "id": sub.id,
        "ai_detected": bool(sub.ai_detected),
        "ai_declared": bool(getattr(sub, "ai_declared", False)),
        "ai_made": bool(sub.ai_declared or sub.ai_detected),
        "ai_reasons": list(sub.ai_reasons or []),
        "ai_checked_at": _iso(sub.ai_checked_at),
        "checked": result,
        "message": ("نشانه ساخت با هوش مصنوعی پیدا شد؛ مطلب برای بررسی علامت خورد." if sub.ai_detected
                    else "نشانه‌ای از ساخت با هوش مصنوعی پیدا نشد."),
        "submission": _submission_payload(sub, user=submitter, reviewer=actor),
    }


@router.post("/admin/submissions/{submission_id}/reject")
def reject_submission(submission_id: int, data: RejectIn, request: Request,
                      actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Reject one submission; a Persian note is required so the reason is on record."""
    _require_moderator(actor, db)
    sub = db.get(ContentSubmission, int(submission_id))
    if not sub:
        raise HTTPException(status_code=404, detail="این ارسال پیدا نشد.")
    if sub.status != "pending":
        raise HTTPException(status_code=409, detail="این مورد قبلاً بررسی شده است.")
    note = (data.note or "").strip()
    if not note:
        raise HTTPException(status_code=422, detail="برای رد کردن، یادداشت بنویس.")
    now = _now()
    sub.status = "rejected"
    sub.admin_note = note[:500]
    sub.reviewed_by_id = actor.id
    sub.reviewed_at = now
    audit(db, actor.id, "submission.rejected", request, f"submission {sub.id}")
    db.commit()
    db.refresh(sub)
    submitter = db.get(User, sub.user_id)
    return {
        "ok": True,
        "id": sub.id,
        "status": sub.status,
        "message": "رد شد و یادداشتت ثبت شد.",
        "submission": _submission_payload(sub, user=submitter, reviewer=actor),
    }
