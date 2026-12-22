"""User-submitted GitHub projects for the /github directory (release 108).

A signed-in visitor sends a GitHub repository address (or picks a suggested one from the
page). The server parses ``https://github.com/owner/repo``, checks the repository with the
public GitHub API when it can be reached (no token needed; a token only raises the hourly
limit) and falls back to the basic checks and the visitor's own description when the API
is unavailable. Approved rows are the square cards on /github: name, description, stars,
language, topics and a link to the repo / its Releases page. Nothing from the repository
is ever copied onto this server.

The queue is read in the panel at /admin/github-projects with the same capability as the
listing review queue (``moderate_listings``).
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import current_user, field_error, require_scope, token_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import GithubProject, User
from app.services.accounts import audit
from app.services.github_projects import (
    MAX_DESCRIPTION,
    GithubProjectError,
    fetch_repo_metadata,
    parse_repo_url,
)
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import CAPABILITY_DENIED_FA, has_capability

router = APIRouter(prefix="/api", tags=["github-projects"])

STATUSES = ("pending", "approved", "rejected")
STATUS_LABELS_FA = {
    "pending": "در انتظار بررسی",
    "approved": "تأییدشده",
    "rejected": "ردشده",
}


class GithubProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: str = Field(default="", max_length=512)
    description: str = Field(default="", max_length=MAX_DESCRIPTION)


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(default="", max_length=500)


def _require_moderator(actor: User, db: Session) -> None:
    if not has_capability(actor, "moderate_listings", db):
        raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _project_payload(row: GithubProject, submitter: User | None = None,
                     reviewer: User | None = None) -> dict:
    return {
        "id": row.id,
        "owner_login": row.owner_login,
        "repo_name": row.repo_name,
        "full_name": f"{row.owner_login}/{row.repo_name}",
        "url": row.url,
        "description": row.description or "",
        "stars": int(row.stars or 0),
        "language": row.language or "",
        "last_release_tag": row.last_release_tag or "",
        "last_release_url": row.last_release_url or "",
        "releases_url": f"{row.url}/releases",
        "topics": list(row.topics or []),
        "status": row.status,
        "status_label": STATUS_LABELS_FA.get(row.status, row.status),
        "admin_note": row.admin_note or "",
        "submitter_name": (submitter.display_name or submitter.username) if submitter else "",
        "submitter_username": submitter.username if submitter else "",
        "reviewed_by": (reviewer.display_name or reviewer.username) if reviewer else "",
        "created_at": _iso(row.created_at),
        "reviewed_at": _iso(row.reviewed_at),
    }


@router.get("/github-projects")
def public_github_projects(db: Session = Depends(get_db)):
    """Every approved project as card data, most starred first."""
    rows = (db.query(GithubProject)
              .filter(GithubProject.status == "approved")
              .order_by(GithubProject.stars.desc(), GithubProject.id.desc())
              .limit(200).all())
    total = db.query(func.count(GithubProject.id)).filter(GithubProject.status == "approved").scalar() or 0
    return {"items": [_project_payload(row) for row in rows], "total": int(total)}


@router.post("/github-projects", status_code=201)
def submit_github_project(data: GithubProjectIn, request: Request,
                          user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Submit one repo address; the row waits for an admin in /admin/github-projects."""
    require_scope(request, "comment")
    limiter.check(request, bucket="github-project", limit=10, window_seconds=3600,
                  message="از این دستگاه زیاد پروژه فرستاده شد؛ کمی بعد دوباره امتحان کن.")
    try:
        parsed = parse_repo_url(data.url)
    except GithubProjectError as exc:
        raise field_error(exc.field, exc.message) from None
    try:
        meta = fetch_repo_metadata(parsed["owner_login"], parsed["repo_name"])
    except GithubProjectError as exc:
        raise field_error(exc.field, exc.message) from None
    except Exception:
        meta = {"available": False}

    description = ""
    if meta.get("available"):
        description = str(meta.get("description") or "").strip()
    if not description:
        description = str(data.description or "").strip()
    description = description[:MAX_DESCRIPTION]

    existing = (db.query(GithubProject)
                  .filter(GithubProject.full_name_key == parsed["full_name_key"]).first())
    now = _now()
    if existing is not None and existing.status in {"pending", "approved"}:
        raise HTTPException(status_code=409, detail="این ریپو قبلاً ثبت شده و تو صف یا فهرست هست.")
    if existing is not None and existing.status == "rejected":
        row = existing
        row.status = "pending"
        row.admin_note = ""
        row.reviewed_by_id = None
        row.reviewed_at = None
        row.submitted_by = user.id
        row.updated_at = now
    else:
        row = GithubProject(created_at=now, updated_at=now, submitted_by=user.id, status="pending")
        db.add(row)
    row.owner_login = parsed["owner_login"]
    row.repo_name = parsed["repo_name"]
    row.full_name_key = parsed["full_name_key"]
    row.url = meta.get("url") or parsed["url"]
    row.description = description
    row.stars = int(meta.get("stars") or 0)
    row.language = str(meta.get("language") or "")[:40]
    row.last_release_tag = str(meta.get("last_release_tag") or "")[:120]
    row.last_release_url = str(meta.get("last_release_url") or "")[:512]
    row.topics = list(meta.get("topics") or [])
    try:
        db.flush()
        audit(db, user.id, "github_project.created", request,
              f"github project {row.id}; {parsed['full_name']}")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="این ریپو قبلاً ثبت شده و تو صف یا فهرست هست.") from None
    db.refresh(row)
    return {
        "ok": True,
        "id": row.id,
        "status": row.status,
        "message": "پروژه ثبت شد و رفت برای بررسی؛ بعد از تأیید توی صفحهٔ پروژه‌های گیت‌هاب دیده می‌شه.",
    }


@router.get("/admin/github-projects")
def admin_github_projects(status: str = "pending", q: str = "",
                          page: int = 1, per_page: int = DEFAULT_PER_PAGE,
                          actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_moderator(actor, db)
    query = db.query(GithubProject)
    wanted = (status or "").strip()
    if wanted in STATUSES:
        query = query.filter(GithubProject.status == wanted)
    elif wanted not in {"all", ""}:
        raise HTTPException(status_code=422, detail="وضعیت درخواستی معتبر نیست.")
    needle = str(q or "").strip()[:100]
    if needle:
        like = "%" + needle.replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(or_(
            GithubProject.owner_login.ilike(like, escape="\\"),
            GithubProject.repo_name.ilike(like, escape="\\"),
            GithubProject.description.ilike(like, escape="\\"),
            GithubProject.language.ilike(like, escape="\\"),
        ))
    rows, meta = paginate(query.order_by(GithubProject.id.desc()), page, per_page)
    people_ids = {row.submitted_by for row in rows} | {row.reviewed_by_id for row in rows if row.reviewed_by_id}
    people = ({u.id: u for u in db.query(User).filter(User.id.in_(people_ids)).all()}
              if people_ids else {})
    counts = {
        "all": db.query(func.count(GithubProject.id)).scalar() or 0,
        "pending": db.query(func.count(GithubProject.id)).filter(GithubProject.status == "pending").scalar() or 0,
        "approved": db.query(func.count(GithubProject.id)).filter(GithubProject.status == "approved").scalar() or 0,
        "rejected": db.query(func.count(GithubProject.id)).filter(GithubProject.status == "rejected").scalar() or 0,
    }
    return {
        "items": [_project_payload(row, submitter=people.get(row.submitted_by),
                                   reviewer=people.get(row.reviewed_by_id)) for row in rows],
        "counts": counts,
        **meta,
    }


@router.post("/admin/github-projects/{project_id}/approve")
def approve_github_project(project_id: int, data: ReviewIn, request: Request,
                           actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_moderator(actor, db)
    row = db.get(GithubProject, int(project_id))
    if not row:
        raise HTTPException(status_code=404, detail="این پروژه پیدا نشد.")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="این مورد قبلاً بررسی شده است.")
    row.status = "approved"
    row.reviewed_by_id = actor.id
    row.reviewed_at = _now()
    if data.note:
        row.admin_note = data.note.strip()[:500]
    audit(db, actor.id, "github_project.approved", request, f"github project {row.id}")
    db.commit()
    db.refresh(row)
    submitter = db.get(User, row.submitted_by) if row.submitted_by else None
    return {
        "ok": True,
        "id": row.id,
        "status": row.status,
        "message": "تأیید شد و روی صفحهٔ پروژه‌های گیت‌هاب نشون داده می‌شه.",
        "project": _project_payload(row, submitter=submitter, reviewer=actor),
    }


@router.post("/admin/github-projects/{project_id}/reject")
def reject_github_project(project_id: int, data: ReviewIn, request: Request,
                          actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_moderator(actor, db)
    row = db.get(GithubProject, int(project_id))
    if not row:
        raise HTTPException(status_code=404, detail="این پروژه پیدا نشد.")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="این مورد قبلاً بررسی شده است.")
    note = (data.note or "").strip()
    if not note:
        raise HTTPException(status_code=422, detail="برای رد کردن، یادداشت بنویس.")
    row.status = "rejected"
    row.admin_note = note[:500]
    row.reviewed_by_id = actor.id
    row.reviewed_at = _now()
    audit(db, actor.id, "github_project.rejected", request, f"github project {row.id}")
    db.commit()
    db.refresh(row)
    submitter = db.get(User, row.submitted_by) if row.submitted_by else None
    return {
        "ok": True,
        "id": row.id,
        "status": row.status,
        "message": "رد شد و یادداشتت ثبت شد.",
        "project": _project_payload(row, submitter=submitter, reviewer=actor),
    }
