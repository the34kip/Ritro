"""The general feedback form: «کار نکردن لینک دانلود یا هرچیزی رو گزارش کنن».

One place for anything a visitor wants to tell the site: a download link that does not
open, a file that is not what the page says, wrong information, a request for something
missing, or anything else. It is deliberately separate from the broken-link button on a
listing page, which is a shortcut that prefills this same record with ``kind=broken_link``
and the listing.

No account is needed and no CAPTCHA service, outside widget or outgoing mail is involved:
the row in ``feedback`` is the source of truth, and staff read it in the panel. A signed-in
visitor's account is attached when there is one, so a reply is possible without asking.

Three quiet guards, all of them cheap:

* a per-address rate limit, the same shape the report endpoint uses;
* a honeypot field (``hp``) that a person never sees and never fills — a filled one is
  answered as a success and stored nowhere, so a bot neither learns nor retries;
* a duplicate window: the same visitor, the same listing and the same kind inside six
  hours is one message, not two. ``source_key`` (a short hash of address and browser) is
  what makes that possible without keeping anybody's address.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import DownloadListing, Feedback, User
from app.services.accounts import audit
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CONTENT_ROLES, has_capability
from app.services import xp

router = APIRouter(prefix="/api", tags=["feedback"])

KINDS = ("broken_link", "wrong_file", "wrong_info", "request", "other")
KIND_LABELS_FA = {
    "broken_link": "لینک دانلود کار نمی‌کنه",
    "wrong_file": "فایل با توضیحات نمی‌خونه",
    "wrong_info": "اطلاعات صفحه اشتباهه",
    "request": "یه چیزی رو می‌خوام",
    "other": "یه چیز دیگه",
}
STATUSES = ("open", "read", "resolved")
STATUS_LABELS_FA = {"open": "باز", "read": "خونده‌شده", "resolved": "حل‌شده"}
DUPLICATE_WINDOW_HOURS = 6
MAX_PAGE_URL = 1024
MAX_MESSAGE = 2000
MIN_MESSAGE = 10


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: str = Field(default="other", max_length=24)
    message: str = Field(min_length=MIN_MESSAGE, max_length=MAX_MESSAGE)
    # The listing page the form was opened from; empty when it was opened on its own.
    listing_slug: str = Field(default="", max_length=160)
    # What the visitor typed as the item: a title, or the address of a page.
    item: str = Field(default="", max_length=160)
    page_url: str = Field(default="", max_length=MAX_PAGE_URL)
    contact: str = Field(default="", max_length=320)
    # A field no person ever fills in. Anything in it is a bot.
    hp: str = Field(default="", max_length=200)


class FeedbackUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: str = Field(pattern=r"^(open|read|resolved)$")
    note: str = Field(default="", max_length=1000)


def _is_content(user: User | None, db=None) -> bool:
    return has_capability(user, "manage_feedback", db)


def _source_key(request: Request) -> str:
    """A short, one-way tag for this visitor: address plus browser, nothing readable.

    It exists only so the same person's identical repeat is silently folded; it is never
    shown, never searched and never linked back to an address.
    """
    host = (request.client.host if request.client else "") or ""
    agent = (request.headers.get("user-agent") or "")[:200]
    return hashlib.sha256(f"{host}|{agent}".encode("utf-8", "ignore")).hexdigest()[:32]


def _clean_page_url(value: str) -> str:
    """A page link as given: an internal path or an http(s) address. Anything else is dropped."""
    text = (value or "").strip()
    if not text:
        return ""
    if text.startswith("/") and not text.startswith("//"):
        return text[:MAX_PAGE_URL]
    lowered = text.lower()
    if lowered.startswith("https://") or lowered.startswith("http://"):
        return text[:MAX_PAGE_URL]
    return ""


def _find_listing(db: Session, slug: str, item: str) -> DownloadListing | None:
    """Attach the listing the message is about, when one can be named without guessing.

    First the slug the page sent (the form opened from a listing), then the item the person
    typed when it is exactly a listing's slug or its title. No fuzzy matching: a message
    attached to the wrong listing is worse than one attached to none.
    """
    if slug:
        row = db.query(DownloadListing).filter(DownloadListing.slug == slug.strip()).first()
        if row is not None:
            return row
    needle = (item or "").strip()
    if not needle:
        return None
    slugish = needle.lstrip("/").split("?")[0].rstrip("/")
    if slugish.lower().startswith("downloads/"):
        slugish = slugish[len("downloads/"):]
    if slugish:
        row = db.query(DownloadListing).filter(func.lower(DownloadListing.slug) == slugish.lower()).first()
        if row is not None:
            return row
    return (db.query(DownloadListing)
              .filter(func.lower(DownloadListing.title) == needle.lower())
              .order_by(DownloadListing.id.desc())
              .first())


@router.post("/feedback", status_code=201)
def create_feedback(data: FeedbackIn, request: Request,
                    user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    """Take one message from the feedback form. No account, no login, no mail."""
    limiter.check(request, bucket="feedback", limit=10, window_seconds=3600)

    # A bot that filled the hidden field gets the ordinary success and leaves no row.
    if (data.hp or "").strip():
        return {"ok": True, "duplicate": True, "id": None,
                "message": "رسید دستمون؛ می‌ریم نگاهش کنیم."}

    kind = (data.kind or "other").strip()
    if kind not in KINDS:
        raise HTTPException(status_code=422, detail="نوع گزارش معتبر نیست.")
    message = (data.message or "").strip()
    if len(message) < MIN_MESSAGE:
        raise HTTPException(status_code=422, detail="یه کم بیشتر توضیح بده تا بفهمیم چی شده.")
    listing = _find_listing(db, data.listing_slug, data.item)
    page_url = _clean_page_url(data.page_url)
    item_label = (data.item or "").strip()[:160]
    if not item_label and page_url:
        item_label = page_url[:160]

    key = _source_key(request)
    since = datetime.now(timezone.utc) - timedelta(hours=DUPLICATE_WINDOW_HOURS)
    duplicate = (db.query(Feedback.id)
                   .filter(Feedback.source_key == key,
                           Feedback.kind == kind,
                           Feedback.listing_id == (listing.id if listing else None),
                           Feedback.created_at >= since).first())
    if duplicate:
        return {"ok": True, "duplicate": True, "id": None,
                "message": "این رو قبلاً فرستادی و دستمونه؛ لازم نیست دوباره بفرستی."}

    row = Feedback(user_id=user.id if user else None,
                   contact=(data.contact or "").strip()[:320],
                   kind=kind,
                   listing_id=listing.id if listing else None,
                   item_label=item_label,
                   page_url=page_url,
                   message=message[:MAX_MESSAGE],
                   status="open",
                   source_key=key)
    db.add(row)
    db.flush()
    audit(db, user.id if user else None, "feedback.created", request,
          f"feedback {row.id}; kind {kind}; listing {row.listing_id or '-'}")
    db.commit()
    return {"ok": True, "duplicate": False, "id": row.id,
            "message": "رسید دستمون؛ می‌ریم نگاهش کنیم."}


@router.get("/admin/feedback")
def list_feedback(status: str = "open", kind: str = "", q: str = "", page: int = 1,
                  per_page: int = DEFAULT_PER_PAGE, limit: int | None = None,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The panel's queue, paged on the server; ``q`` searches message, item and reporter."""
    if not _is_content(user, db):
        raise HTTPException(status_code=403,
                            detail="مدیریت بازخورد برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    if limit is not None:
        per_page = limit
    query = db.query(Feedback)
    wanted = (status or "").strip()
    if wanted in STATUSES:
        query = query.filter(Feedback.status == wanted)
    elif wanted not in {"all", ""}:
        raise HTTPException(status_code=422, detail="وضعیت درخواستی معتبر نیست.")
    wanted_kind = (kind or "").strip()
    if wanted_kind in KINDS:
        query = query.filter(Feedback.kind == wanted_kind)
    elif wanted_kind not in {"", "all"}:
        raise HTTPException(status_code=422, detail="نوع درخواستی معتبر نیست.")
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        matching_users = (db.query(User.id)
                          .filter(or_(User.display_name.ilike(like, escape="\\"),
                                      User.username.ilike(like, escape="\\"))))
        query = query.filter(or_(
            Feedback.message.ilike(like, escape="\\"),
            Feedback.contact.ilike(like, escape="\\"),
            Feedback.item_label.ilike(like, escape="\\"),
            Feedback.page_url.ilike(like, escape="\\"),
            Feedback.user_id.in_(matching_users),
        ))

    rows, meta = paginate(query.order_by(Feedback.created_at.desc(), Feedback.id.desc()),
                          page, per_page)
    listing_ids = {row.listing_id for row in rows if row.listing_id}
    listings = ({row.id: row for row in
                 db.query(DownloadListing).filter(DownloadListing.id.in_(listing_ids)).all()}
                if listing_ids else {})
    people = {}
    user_ids = {row.user_id for row in rows if row.user_id} | {row.handled_by_id for row in rows if row.handled_by_id}
    if user_ids:
        people = {row.id: (row.display_name or row.username) for row in
                  db.query(User).filter(User.id.in_(user_ids)).all()}

    items = []
    for row in rows:
        listing = listings.get(row.listing_id) if row.listing_id else None
        items.append({
            "id": row.id,
            "kind": row.kind,
            "kind_label": KIND_LABELS_FA.get(row.kind, row.kind),
            "status": row.status,
            "status_label": STATUS_LABELS_FA.get(row.status, row.status),
            "message": row.message,
            "contact": row.contact,
            "item_label": row.item_label,
            "page_url": row.page_url,
            "listing_id": row.listing_id,
            "listing_slug": listing.slug if listing else "",
            "listing_title": listing.title if listing else "",
            "listing_missing": bool(row.listing_id and not listing),
            "note": row.note,
            "reporter": (people.get(row.user_id) if row.user_id else "") or "مهمان",
            "signed_in": bool(row.user_id),
            "handled_by": people.get(row.handled_by_id, "") if row.handled_by_id else "",
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        })

    counts = dict(db.query(Feedback.status, func.count(Feedback.id))
                    .group_by(Feedback.status).all())
    kind_counts = dict(db.query(Feedback.kind, func.count(Feedback.id))
                         .group_by(Feedback.kind).all())
    return {"items": items,
            "counts": {key: int(value) for key, value in counts.items()},
            "kind_counts": {key: int(value) for key, value in kind_counts.items()},
            "kinds": [{"value": value, "label": KIND_LABELS_FA[value]} for value in KINDS],
            "statuses": [{"value": value, "label": STATUS_LABELS_FA[value]} for value in STATUSES],
            **meta}


@router.patch("/admin/feedback/{feedback_id}")
def update_feedback(feedback_id: int, data: FeedbackUpdateIn, request: Request,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Move one message along: read it, resolve it, reopen it, and leave a note."""
    if not _is_content(user, db):
        raise HTTPException(status_code=403, detail="Administrator access required")
    row = db.get(Feedback, feedback_id)
    if row is None:
        raise HTTPException(status_code=404, detail="این پیام پیدا نشد.")
    row.status = data.status
    if data.note:
        row.note = (data.note or "").strip()[:1000]
    # A reopened message goes back to the queue unhandled; a handled one remembers who.
    row.handled_by_id = user.id if data.status in {"read", "resolved"} else None
    row.updated_at = datetime.now(timezone.utc)
    awarded = 0
    if data.status in {"read", "resolved"} and row.user_id:
        reporter = db.get(User, row.user_id)
        if reporter is not None:
            awarded = xp.award(db, reporter, "feedback_reviewed", "feedback", row.id)
    audit(db, user.id, f"feedback.{row.status}", request, f"feedback {row.id}")
    db.commit()
    return {"ok": True, "id": row.id, "status": row.status, "status_label": STATUS_LABELS_FA.get(row.status, row.status),
            "note": row.note, "handled_by": user.display_name or user.username,
            "xp_awarded": awarded}
