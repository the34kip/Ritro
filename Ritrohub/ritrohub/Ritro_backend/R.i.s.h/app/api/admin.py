"""Admin panel API: overview counts, the user panel, staff list, audit log and the
admin-email allowlist.

Everything the creator system, the shop/economy and the file-hosting pipeline used to
expose here was removed in R1-lite. The download review queue and the full listing edit
live in app/api/downloads.py; the source registry in app/api/sources.py.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user, owner_user
from app.core.config import settings
from app.db.session import get_db
from app.models import (
    AdminCapability,
    AdminEmailAllowlist,
    AuditLog,
    CommunityPost,
    CommunityTopic,
    ContentSubmission,
    DownloadComment,
    DownloadListing,
    Feedback,
    GithubProject,
    ListingReport,
    SessionToken,
    SourceSite,
    SupportTicket,
    Tag,
    User,
)
from app.schemas.schemas import UserAdminIn
from app.services import comment_lifecycle
from app.services import pro as pro_service
from app.services import ratings as rating_service
from app.services import visits as visit_service
from app.services import urls as site_urls
from app.services.accounts import audit, configured_owner_github_id
from app.services.pagination import DEFAULT_PER_PAGE, paginate
from app.services.roles import (
    CAPABILITY_DEFS,
    CAPABILITY_KEYS,
    MATRIX_ROLES,
    ROLE_DEFAULT_CAPABILITIES,
    ROLE_LABELS_FA,
    capabilities,
    effective_capabilities,
    has_capability,
    is_admin,
    is_content,
    is_owner,
)
from app.services.phone import mask_phone

router = APIRouter(prefix="/api/admin", tags=["admin"])

MAX_PINNED_PER_LISTING = 0   # 0 = no cap: an admin pins as many as they like


def _gamebanana_last(db: Session):
    """Newest GameBanana import run for the dashboard, or None (never raises)."""
    try:
        from app.services import import_mods
        return import_mods.last_run_summary(db)
    except Exception:
        return None


def _now():
    return datetime.now(timezone.utc)


def _require(user: User, capability: str, db: Session) -> None:
    if not has_capability(user, capability, db):
        raise HTTPException(
            status_code=403,
            detail="این دسترسی برای حساب تو خاموشه؛ از مالک بخواه از «فضای مالک» روشنش کنه.",
        )


@router.get("/overview")
def overview(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The panel's front page: counts and this account's own capabilities.

    Content admins read it too (they run the catalogue and the queues), so the owner
    block — the configured GitHub identity and the account it proves — is only filled in
    for an admin or the owner.
    """
    if not is_content(actor):
        raise HTTPException(status_code=403, detail="Administrator access required")
    owner = db.query(User).filter(User.github_id == configured_owner_github_id()).first()
    return {
        "users": db.query(User).count(),
        "downloads_pending": db.query(DownloadListing).filter(DownloadListing.status == "pending").count(),
        "downloads_approved": db.query(DownloadListing).filter(DownloadListing.status == "approved").count(),
        "comments": db.query(DownloadComment).count(),
        "community_topics": db.query(CommunityTopic).filter(CommunityTopic.deleted_at.is_(None)).count(),
        "community_posts": db.query(CommunityPost).filter(CommunityPost.deleted_at.is_(None)).count(),
        # Notes written to exactly one account («فقط برای یک نفر»): the panel's own queue.
        "comments_private": db.query(DownloadComment)
                               .filter(DownloadComment.visible_to_user_id.isnot(None)).count(),
        "sources": db.query(SourceSite).count(),
        "sources_active": db.query(SourceSite).filter(SourceSite.is_active.is_(True)).count(),
        "tickets_open": db.query(SupportTicket).filter(SupportTicket.status.in_(["open", "reviewing"])).count(),
        "reports_open": db.query(ListingReport).filter(ListingReport.status == "open").count(),
        # The general feedback queue (/feedback): what visitors reported, newest first.
        "feedback_open": db.query(Feedback).filter(Feedback.status == "open").count(),
        # User content submissions (/submit): waiting in /admin/submissions, and paid ones
        # still waiting for the owner to confirm payment.
        "submissions_pending": db.query(ContentSubmission)
                                 .filter(ContentSubmission.status == "pending").count(),
        "submissions_total": db.query(ContentSubmission).count(),
        # Release 108: GitHub project submissions waiting in /admin/github-projects.
        "github_projects_pending": db.query(GithubProject)
                                     .filter(GithubProject.status == "pending").count(),
        "tags_total": db.query(Tag).count(),
        "tags_pending": db.query(Tag).filter(Tag.approved.is_(False)).count(),
        # Today's public page visits (release 50): the aggregated counter for the Tehran day.
        "visits_today": visit_service.total_hits(db, visit_service.tehran_day()),
        # The quiet comments whose two weeks are nearly up: the panel's «در معرض حذف»
        # block can keep any of them with one press before the sweep takes them.
        "comments_expiring": comment_lifecycle.purge_preview(db, hours=48),
        # Stars: how many ratings exist, how many listings have any, and their average.
        **rating_service.summary(db),
        # Release 54: the newest GameBanana pipeline run (time + count) for the dashboard's
        # «وضعیت آخرین اجرای گیم‌بانانا» line; None until the tick has run once.
        "gamebanana_last": _gamebanana_last(db),
        # Private launch: is the poster up, and how close the directory is to opening itself.
        # Which panel sections this account may use: the hub hides the rest, and every
        # route behind them asks the same question again before it writes anything.
        "capabilities": capabilities(actor, db),
        "role_label": ROLE_LABELS_FA.get(actor.role, actor.role),
        # Release 78: whether this account is an active Pro one, so the listing form may
        # draw the «ظاهر خاص» section (the server checks it again on save).
        "is_pro": pro_service.is_pro(actor),
        "pro_auto": pro_service.is_staff_pro(actor),
        "pro_expires_at": (actor.pro_expires_at.isoformat() if getattr(actor, "pro_expires_at", None) else None),
        "owner": ({"provider": settings.owner_provider, "github_username": settings.owner_github_username,
                   "github_id": configured_owner_github_id(),
                   "account_id": owner.id if owner else None,
                   "account_username": owner.username if owner else None,
                   "authenticated": bool(owner and owner.role == "owner")}
                  if is_admin(actor) else None),
    }


@router.get("/users")
def users(q: str = "", role: str = "", page: int = 1, per_page: int = DEFAULT_PER_PAGE,
          actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The people table, paged on the server.

    ``q`` searches email/username/display name and ``role`` filters by one role; both stay
    in the query string alongside ``page``/``per_page``. The response keeps ``items`` and
    ``new_accounts`` and adds ``page``, ``per_page``, ``total``, ``pages`` and
    ``role_counts`` (counts across the whole filtered result, not only this page).
    """
    _require(actor, "view_users", db)
    query = db.query(User)
    if q.strip():
        needle = "%" + q.strip()[:100].replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter((User.email.ilike(needle, escape="\\")) | (User.username.ilike(needle, escape="\\")) | (User.display_name.ilike(needle, escape="\\")))
    role_counts_query = query
    wanted_role = (role or "").strip()
    if wanted_role and wanted_role in {"member", "content_admin", "admin", "owner"}:
        query = query.filter(User.role == wanted_role)
    now = _now()
    fresh_cutoff = now - timedelta(hours=24)
    rows, meta = paginate(query.order_by(User.created_at.desc()), page, per_page)
    def is_new(u: User) -> bool:
        created = u.created_at if u.created_at.tzinfo else u.created_at.replace(tzinfo=timezone.utc)
        return created > fresh_cutoff
    role_counts = {key: 0 for key in ("member", "content_admin", "admin", "owner")}
    for key, count in (role_counts_query.with_entities(User.role, func.count(User.id))
                         .group_by(User.role).all()):
        role_counts[str(key)] = int(count)
    new_accounts = (role_counts_query.filter(User.created_at > fresh_cutoff).count())
    return {"items": [{"id": u.id, "email": u.email, "username": u.username, "display_name": u.display_name, "role": u.role, "role_label": ROLE_LABELS_FA.get(u.role, u.role),
                       "is_active": u.is_active, "is_trusted": bool(u.is_trusted),
                       "is_pro": pro_service.is_pro(u),
                       "is_pro_auto": pro_service.is_staff_pro(u),
                       "is_pro_flag": bool(getattr(u, "is_pro", False)),
                       "pro_expires_at": (u.pro_expires_at.isoformat() if getattr(u, "pro_expires_at", None) else None),
                       "email_verified": u.email_verified,
                       "comment_muted": bool(getattr(u, "comment_muted", False)),
                       "level": max(1, int(getattr(u, "level", 1) or 1)),
                       "show_level": bool(getattr(u, "show_level", True)),
                       "is_new": is_new(u),
                       "github_id": u.github_id, "github_username": u.github_username, "steam_id": u.steam_id, "steam_persona": u.steam_persona, "phone": mask_phone(u.phone or ""),
                       "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None, "created_at": u.created_at.isoformat()}
                      for u in rows],
            "new_accounts": int(new_accounts),
            "role_counts": role_counts,
            **meta}


class CommentKeptIn(BaseModel):
    """The panel's «نگه‌دار» flag on one comment."""
    kept: bool = True


class CommentPinIn(BaseModel):
    """Pin a comment to the top of its thread, or let it back into the flow."""
    pinned: bool = True


def _admin_comment(db: Session, comment_id: int) -> DownloadComment:
    comment = db.get(DownloadComment, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="این نظر پیدا نشد.")
    return comment


@router.patch("/comments/{comment_id}/keep")
def keep_comment(comment_id: int, data: CommentKeptIn, request: Request,
                 actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """«نگه‌دار»: exempt one comment from the two-week sweep for good, or let it go again.

    Content admins may do it, like the rest of the comment work. Keeping a comment also
    lifts an unpinned one back over the line: the flag is what the sweep reads first.
    """
    _require(actor, "edit_comments", db)
    comment = _admin_comment(db, comment_id)
    comment.kept = bool(data.kept)
    audit(db, actor.id, "admin.comment_keep" if data.kept else "admin.comment_unkeep",
          request, f"comment {comment.id}")
    db.commit()
    return {"ok": True, "id": comment.id, "kept": bool(comment.kept)}


@router.post("/comments/{comment_id}/pin")
def pin_comment(comment_id: int, data: CommentPinIn, request: Request,
                actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pin a comment to the top of its thread, or unpin it (at most three per listing).

    A pinned comment is always exempt from the sweep. Unpinning does not throw it straight
    to the age rule: its clock starts again at that moment (``age_anchor_at``), so it gets
    the full two weeks to collect a star like any other comment.
    """
    _require(actor, "pin_comments", db)
    comment = _admin_comment(db, comment_id)
    if bool(comment.pinned) == bool(data.pinned):
        return {"ok": True, "id": comment.id, "pinned": bool(comment.pinned),
                "pinned_at": comment.pinned_at.isoformat() if comment.pinned_at else None}
    if data.pinned:
        pinned_now = (db.query(DownloadComment)
                        .filter(DownloadComment.listing_id == comment.listing_id,
                                DownloadComment.pinned.is_(True)).count())
        if MAX_PINNED_PER_LISTING and pinned_now >= MAX_PINNED_PER_LISTING:
            raise HTTPException(status_code=422,
                                detail=f"برای هر مطلب حداکثر {MAX_PINNED_PER_LISTING} نظر می‌شه سنجاق کرد.")
        comment.pinned = True
        comment.pinned_at = _now()
        comment.age_anchor_at = None
    else:
        comment.pinned = False
        comment.pinned_at = None
        # The two-week clock starts again here, so unpinning never means instant removal.
        comment.age_anchor_at = _now()
    audit(db, actor.id, "admin.comment_pin" if data.pinned else "admin.comment_unpin",
          request, f"comment {comment.id}")
    db.commit()
    return {"ok": True, "id": comment.id, "pinned": bool(comment.pinned),
            "pinned_at": comment.pinned_at.isoformat() if comment.pinned_at else None}


@router.get("/comments")
def admin_comments(scope: str = "private", page: int = 1, per_page: int = DEFAULT_PER_PAGE,
                   actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The comments the panel keeps an eye on, newest first, paged on the server.

    ``scope=private`` (the default) lists the notes written to exactly one account; ``all``
    lists every comment. The response keeps ``items``, ``counts`` and ``scope`` and adds
    ``page``, ``per_page``, ``total`` and ``pages``.
    """
    _require(actor, "edit_comments", db)
    query = db.query(DownloadComment)
    if (scope or "private").strip().lower() != "all":
        query = query.filter(DownloadComment.visible_to_user_id.isnot(None))
    rows, meta = paginate(query.order_by(DownloadComment.created_at.desc()), page, per_page)
    if not rows:
        return {"items": [], "counts": {"private": 0, "total": db.query(DownloadComment).count()},
                "scope": scope, **meta}

    def people(ids: set[int]) -> dict[int, dict]:
        if not ids:
            return {}
        return {u.id: {"username": u.username, "display_name": u.display_name or u.username,
                       "public_id": u.public_id or ""}
                for u in db.query(User).filter(User.id.in_(ids)).all()}

    authors = people({row.author_id for row in rows})
    targets = people({row.visible_to_user_id for row in rows if row.visible_to_user_id})
    listing_ids = {row.listing_id for row in rows}
    listings = {row.id: row for row in
                db.query(DownloadListing).filter(DownloadListing.id.in_(listing_ids)).all()}
    items = []
    for row in rows:
        listing = listings.get(row.listing_id)
        author = authors.get(row.author_id, {})
        body = (row.body or "").strip().replace("\n", " ")
        items.append({
            "id": row.id,
            "body": body[:400] + ("…" if len(body) > 400 else ""),
            "author": author.get("display_name", "کاربر Ritro"),
            "author_username": author.get("username", ""),
            "author_public_id": author.get("public_id", ""),
            # Who it was for — the one note the panel has to show next to a private comment.
            "visible_to": targets.get(row.visible_to_user_id or 0, {}).get("display_name", ""),
            "visible_to_username": targets.get(row.visible_to_user_id or 0, {}).get("username", ""),
            "private": row.visible_to_user_id is not None,
            "parent_id": row.parent_id,
            "star_count": int(row.star_count or 0),
            "listing_id": row.listing_id,
            "listing_title": listing.title if listing else "",
            "listing_slug": listing.slug if listing else "",
            "listing_url": site_urls.listing_path(listing) if listing else "",
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })
    return {"items": items,
            "counts": {"private": db.query(DownloadComment)
                                    .filter(DownloadComment.visible_to_user_id.isnot(None)).count(),
                       "total": db.query(DownloadComment).count()},
            "scope": scope, **meta}


@router.delete("/comments/{comment_id}")
def admin_delete_comment(comment_id: int, request: Request,
                         actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Remove one comment (and any replies hanging off it) from the panel.

    Content admins may do it, including for a private note: what one account wrote to
    another is not untouchable. Stars and replies are removed in the same statement, because
    a SQLite development database does not enforce the cascade on its own.
    """
    _require(actor, "edit_comments", db)
    comment = _admin_comment(db, comment_id)
    reply_ids = [int(cid) for (cid,) in
                 db.query(DownloadComment.id)
                   .filter(DownloadComment.parent_id == comment.id).all()]
    ids = [comment.id, *reply_ids]
    audit(db, actor.id, "admin.comment_delete", request,
          f"comment {comment.id}" + (" private" if comment.visible_to_user_id else ""))
    from app.models import CommentStar
    db.query(CommentStar).filter(CommentStar.comment_id.in_(ids)).delete(synchronize_session=False)
    db.query(DownloadComment).filter(DownloadComment.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "id": comment.id, "deleted": ids}


class CommentMuteIn(BaseModel):
    """Set or clear the comment mute flag on one account."""
    muted: bool


@router.patch("/users/{user_id}/comments")
def mute_user_comments(user_id: int, data: CommentMuteIn, request: Request,
                       actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """بی‌صدا کردن یک حساب: content admins may stop an account from commenting.

    The comment endpoint asks the same flag before it writes, so this cannot be bypassed by
    posting to the address directly. Rating and the library are untouched.
    """
    if not (has_capability(actor, "edit_comments", db) or has_capability(actor, "manage_users", db)):
        raise HTTPException(status_code=403,
                            detail="این دسترسی برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.role == "owner" and actor.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can mute an owner account.")
    if bool(getattr(target, "comment_muted", False)) == bool(data.muted):
        return {"ok": True, "id": target.id, "comment_muted": bool(data.muted)}
    target.comment_muted = bool(data.muted)
    audit(db, actor.id, "admin.comment_mute" if data.muted else "admin.comment_unmute",
          request, f"user {target.id}")
    db.commit()
    return {"ok": True, "id": target.id, "comment_muted": bool(data.muted)}


@router.patch("/users/{user_id}")
def update_user(user_id: int, data: UserAdminIn, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot change your own role or status.")
    if target.role == "owner" and actor.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can manage an owner account.")
    if not (has_capability(actor, "manage_users", db) or has_capability(actor, "manage_staff", db)):
        raise HTTPException(status_code=403,
                            detail="این دسترسی برای حساب تو خاموشه؛ از مالک بخواه روشنش کنه.")
    if data.role is not None and data.role != target.role:
        if not has_capability(actor, "manage_staff", db):
            raise HTTPException(status_code=403, detail="عوض کردن نقش کارمند‌ها برای حساب تو خاموشه.")
        if target.role == "owner":
            raise HTTPException(status_code=400, detail="Owner role is fixed by the configured GitHub numeric identity.")
        if data.role == "owner":
            raise HTTPException(status_code=400, detail="Owner cannot be assigned through the admin API; sign in with the configured GitHub account.")
        if data.role == "admin" and target.role != "admin":
            audit(db, actor.id, "owner.admin_grant", request, f"user {target.id}")
        elif target.role == "admin" and data.role != "admin":
            audit(db, actor.id, "owner.admin_revoke", request, f"user {target.id} -> {data.role}")
        else:
            audit(db, actor.id, "owner.role_change", request, f"user {target.id}: {target.role} -> {data.role}")
        target.role = data.role
    if data.is_trusted is not None and data.is_trusted != bool(target.is_trusted):
        if not has_capability(actor, "manage_staff", db):
            raise HTTPException(status_code=403, detail="تعیین کاربر ویژه برای حساب تو خاموشه.")
        audit(db, actor.id, "owner.trusted_grant" if data.is_trusted else "owner.trusted_revoke",
              request, f"user {target.id}")
        target.is_trusted = data.is_trusted
    if data.is_active is not None and data.is_active != target.is_active:
        if not has_capability(actor, "manage_users", db):
            raise HTTPException(status_code=403, detail="فعال یا غیرفعال کردن حساب برای تو خاموشه.")
        if target.role == "owner":
            raise HTTPException(status_code=400, detail="Owner accounts cannot be disabled from the user panel.")
        audit(db, actor.id, "admin.user_enable" if data.is_active else "admin.user_disable", request, f"user {target.id}")
        target.is_active = data.is_active
        if not data.is_active:
            db.query(SessionToken).filter(SessionToken.user_id == target.id).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "id": target.id, "role": target.role, "is_active": target.is_active,
            "is_trusted": bool(target.is_trusted)}


@router.get("/users/{user_id}/sessions")
def user_sessions(user_id: int, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_users", db)
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    now = _now()
    rows = db.query(SessionToken).filter(SessionToken.user_id == user_id).order_by(SessionToken.created_at.desc()).limit(100).all()
    return {"items": [{"id": row.id, "created_at": row.created_at.isoformat(), "expires_at": row.expires_at.isoformat(),
                        "expired": row.expires_at.replace(tzinfo=timezone.utc) <= now if row.expires_at.tzinfo is None else row.expires_at <= now}
                       for row in rows]}


@router.delete("/users/{user_id}/sessions/{session_id}")
def revoke_user_session(user_id: int, session_id: int, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_users", db)
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot revoke your own session from the admin panel.")
    if target.role == "owner" and actor.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can revoke an owner session.")
    row = db.query(SessionToken).filter(SessionToken.id == session_id, SessionToken.user_id == user_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(row); audit(db, actor.id, "admin.session_revoke", request, f"user {user_id}, session {session_id}"); db.commit()
    return {"ok": True, "revoked_session_id": session_id}


@router.delete("/users/{user_id}/sessions")
def revoke_user_sessions(user_id: int, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_users", db)
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot revoke your own sessions from the admin panel.")
    if target.role == "owner" and actor.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can revoke an owner sessions.")
    count = db.query(SessionToken).filter(SessionToken.user_id == user_id).delete(synchronize_session=False)
    audit(db, actor.id, "admin.sessions_revoke_all", request, f"user {user_id}, count {count}"); db.commit()
    return {"ok": True, "revoked_count": count}


@router.get("/admins")
def list_admins(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "view_users", db)
    rows = db.query(User).filter(User.role.in_(["owner", "admin", "content_admin"])).order_by(User.role, User.email).all()
    return {"items": [{"id": u.id, "email": u.email, "username": u.username, "role": u.role, "is_active": u.is_active,
                       "email_verified": u.email_verified, "github_id": u.github_id, "github_username": u.github_username,
                       "created_at": u.created_at.isoformat()} for u in rows]}


@router.get("/audit")
def audit_log(page: int = 1, per_page: int = DEFAULT_PER_PAGE, limit: int | None = None,
              actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_users", db)
    if limit is not None:
        per_page = limit
    rows, meta = paginate(db.query(AuditLog).order_by(AuditLog.id.desc()), page, per_page)
    return {"items": [{"id": r.id, "user_id": r.user_id, "action": r.action, "detail": r.detail, "ip": r.ip, "at": r.created_at.isoformat()} for r in rows],
            **meta}


class AdminEmailIn(BaseModel):
    email: EmailStr


@router.get("/owner/summary")
def owner_summary(audit_page: int = 1, audit_per_page: int = 15,
                  _: User = Depends(owner_user), db: Session = Depends(get_db)):
    """The owner's own space: the staff roster, the audit tail and the proved identity.

    Owner-only on the server, not only in the panel: an admin or a content admin gets a 403
    here whatever the page draws. The audit list pages on the server (``audit_page`` /
    ``audit_per_page``) and carries its own ``audit_pagination`` block beside the legacy
    flat fields.
    """
    owner = db.query(User).filter(User.github_id == configured_owner_github_id()).first()
    staff = (db.query(User).filter(User.role.in_(["owner", "admin", "content_admin"]))
             .order_by(User.role.asc(), User.email.asc()).all())
    rows, audit_meta = paginate(db.query(AuditLog).order_by(AuditLog.id.desc()),
                                audit_page, audit_per_page)
    actor_ids = {row.user_id for row in rows if row.user_id}
    actors = ({user.id: (user.display_name or user.username) for user in
               db.query(User).filter(User.id.in_(actor_ids)).all()} if actor_ids else {})
    return {
        "owner": {"provider": settings.owner_provider,
                  "github_username": settings.owner_github_username,
                  "github_id": configured_owner_github_id(),
                  "account_id": owner.id if owner else None,
                  "account_username": owner.username if owner else None,
                  "authenticated": bool(owner and owner.role == "owner")},
        "staff": [{"id": user.id, "username": user.username, "display_name": user.display_name,
                   "email": user.email, "role": user.role,
                   "role_label": ROLE_LABELS_FA.get(user.role, user.role),
                   "is_active": user.is_active, "email_verified": user.email_verified,
                   "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                   "created_at": user.created_at.isoformat()}
                  for user in staff],
        "audit": [{"id": row.id, "at": row.created_at.isoformat(), "action": row.action,
                   "detail": row.detail, "ip": row.ip,
                   "actor": actors.get(row.user_id, "—"), "actor_id": row.user_id}
                  for row in rows],
        "counts": {"staff": len(staff),
                   "admins": sum(1 for user in staff if user.role in {"owner", "admin"}),
                   "users": db.query(User).count(),
                   "audit": db.query(AuditLog).count()},
        "audit_pagination": audit_meta,
    }


@router.get("/admin-email-allowlist")
def list_admin_email_allowlist(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_staff", db)
    rows = db.query(AdminEmailAllowlist).order_by(AdminEmailAllowlist.created_at.desc()).all()
    return {"items": [{"id": r.id, "email": r.email, "created_at": r.created_at.isoformat()} for r in rows]}


@router.post("/admin-email-allowlist")
def add_admin_email_allowlist(data: AdminEmailIn, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_staff", db)
    email = str(data.email).strip().lower()
    row = db.query(AdminEmailAllowlist).filter(AdminEmailAllowlist.email == email).first()
    if row is None:
        row = AdminEmailAllowlist(email=email, created_by=actor.id); db.add(row)
    target = db.query(User).filter(User.email == email, User.email_verified.is_(True)).first()
    if target is not None and target.role != "owner":
        target.role = "admin"
        audit(db, actor.id, "owner.admin_allowlist_add", request, f"verified account {target.id} promoted")
    else:
        audit(db, actor.id, "owner.admin_allowlist_add", request, f"email added; promotion waits for verified login")
    db.commit()
    return {"ok": True, "email": email, "promoted_now": bool(target and target.role == "admin")}


@router.delete("/admin-email-allowlist/{entry_id}")
def remove_admin_email_allowlist(entry_id: int, request: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(actor, "manage_staff", db)
    row = db.get(AdminEmailAllowlist, entry_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Allowlist entry not found")
    email = row.email
    db.delete(row)
    target = db.query(User).filter(User.email == email).first()
    if target is not None and target.role == "admin":
        target.role = "member"
    audit(db, actor.id, "owner.admin_allowlist_remove", request, f"email removed; {email}")
    db.commit()
    return {"ok": True, "email": email}


# --- owner-controlled capability matrix (R1-final8) -------------------------------------

class CapabilityToggleIn(BaseModel):
    """One switch move from the owner's matrix: a role default or one staff account."""
    model_config = ConfigDict(extra="forbid")
    scope: str = Field(pattern=r"^(role|user)$")
    capability: str = Field(min_length=1, max_length=48)
    enabled: bool
    role: str | None = Field(default=None, max_length=16)
    user_id: int | None = None


def _capability_matrix(db: Session) -> dict:
    """The whole matrix the owner's table draws: every capability x role + staff accounts."""
    role_rows = {
        (row.role, row.capability): bool(row.enabled)
        for row in db.query(AdminCapability).filter(AdminCapability.user_id.is_(None)).all()
    }
    staff = (db.query(User)
             .filter(User.role.in_(list(MATRIX_ROLES)))
             .order_by(User.role.asc(), User.username.asc()).all())
    user_rows: dict[int, dict[str, bool]] = {}
    for row in (db.query(AdminCapability)
                .filter(AdminCapability.user_id.isnot(None)).all()):
        if row.user_id is not None:
            user_rows.setdefault(int(row.user_id), {})[row.capability] = bool(row.enabled)

    capabilities_out = []
    for item in CAPABILITY_DEFS:
        key = item["key"]
        roles = {}
        role_sources = {}
        for role in MATRIX_ROLES:
            if (role, key) in role_rows:
                roles[role] = role_rows[(role, key)]
                role_sources[role] = "override"
            else:
                roles[role] = key in ROLE_DEFAULT_CAPABILITIES.get(role, frozenset())
                role_sources[role] = "default"
        capabilities_out.append({
            "key": key,
            "label": item["label"],
            "description": item["description"],
            "owner": True,
            "locked": True,
            "roles": roles,
            "role_sources": role_sources,
        })

    users_out = []
    for user in staff:
        explicit = user_rows.get(user.id, {})
        effective = effective_capabilities(user, db)
        users_out.append({
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name or user.username,
            "role": user.role,
            "role_label": ROLE_LABELS_FA.get(user.role, user.role),
            "overrides": {key: explicit[key] for key in CAPABILITY_KEYS if key in explicit},
            "effective": {key: key in effective for key in CAPABILITY_KEYS},
        })

    return {
        "capabilities": capabilities_out,
        "roles": [
            {"key": "content_admin", "label": ROLE_LABELS_FA["content_admin"]},
            {"key": "admin", "label": ROLE_LABELS_FA["admin"]},
            {"key": "owner", "label": ROLE_LABELS_FA["owner"]},
        ],
        "users": users_out,
        "owner_locked": True,
    }


@router.get("/owner/capabilities")
def get_owner_capabilities(_: User = Depends(owner_user), db: Session = Depends(get_db)):
    """The matrix: every capability, both staff roles, staff accounts and their overrides."""
    return _capability_matrix(db)


@router.patch("/owner/capabilities")
def patch_owner_capabilities(data: CapabilityToggleIn, request: Request,
                             actor: User = Depends(owner_user),
                             db: Session = Depends(get_db)):
    """Switch one capability on or off for a role or one staff account, audited."""
    if data.capability not in CAPABILITY_KEYS:
        raise HTTPException(status_code=422, detail="این قابلیت شناخته‌شده نیست.")
    now = _now()
    if data.scope == "role":
        role = (data.role or "").strip()
        if role not in MATRIX_ROLES:
            raise HTTPException(status_code=422, detail="نقش انتخاب‌شده قابل تغییر نیست؛ فقط مدیر و مدیر محتوا.")
        row = (db.query(AdminCapability)
               .filter(AdminCapability.user_id.is_(None),
                       AdminCapability.role == role,
                       AdminCapability.capability == data.capability).first())
        if row is None:
            row = AdminCapability(role=role, capability=data.capability, enabled=bool(data.enabled))
            db.add(row)
        else:
            row.enabled = bool(data.enabled)
        row.updated_at = now
        row.updated_by = actor.id
        detail = f"role {role} {data.capability}={'on' if data.enabled else 'off'}"
    else:
        if data.user_id is None:
            raise HTTPException(status_code=422, detail="کاربر انتخاب‌شده لازم است.")
        target = db.get(User, int(data.user_id))
        if target is None:
            raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
        if target.role == "owner":
            raise HTTPException(status_code=400, detail="مالک همیشه همهٔ قابلیت‌ها را دارد و محدود نمی‌شود.")
        if target.role not in MATRIX_ROLES:
            raise HTTPException(status_code=422, detail="قابلیت فقط برای مدیر و مدیر محتوا تعیین می‌شود.")
        row = (db.query(AdminCapability)
               .filter(AdminCapability.user_id == target.id,
                       AdminCapability.capability == data.capability).first())
        if row is None:
            row = AdminCapability(user_id=target.id, capability=data.capability,
                                  enabled=bool(data.enabled))
            db.add(row)
        else:
            row.enabled = bool(data.enabled)
        row.updated_at = now
        row.updated_by = actor.id
        detail = f"user {target.id} {data.capability}={'on' if data.enabled else 'off'}"
    audit(db, actor.id, "admin.capability_changed", request, detail)
    db.commit()
    return {"ok": True, **_capability_matrix(db)}


# --- Pro accounts (release 78): owner-only grant, revoke and optional expiry ------------

class ProGrantIn(BaseModel):
    """The owner's switch for one account: turn Pro on (with an optional expiry) or off."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    expires_at: str | None = Field(default=None, max_length=40)


@router.patch("/owner/users/{user_id}/pro")
def set_user_pro(user_id: int, data: ProGrantIn, request: Request,
                 actor: User = Depends(owner_user), db: Session = Depends(get_db)):
    """Grant or revoke Pro on one account. Owner only, on the server, and audited.

    Nobody else may call this: the dependency is ``owner_user`` (403 for admin, content
    admin and members), and the owner panel is the only screen that shows the control.
    An optional expiry may be a date (``YYYY-MM-DD``, end of that day in Tehran time) or an
    ISO datetime; empty means no expiry. Revoking clears the expiry too.
    """
    target = db.get(User, int(user_id))
    if target is None:
        raise HTTPException(status_code=404, detail="کاربر پیدا نشد.")
    now = _now()
    expires = None
    if data.enabled:
        try:
            expires = pro_service.clean_pro_expiry(data.expires_at)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        if expires is not None and expires <= now:
            raise HTTPException(status_code=422, detail="تاریخ پایان پرو باید بعد از الان باشه.")
    was = pro_service.is_pro(target, now)
    target.is_pro = bool(data.enabled)
    target.pro_expires_at = expires if data.enabled else None
    if data.enabled:
        action = "owner.pro_grant" if not was else "owner.pro_update"
        detail = f"user {target.id}" + (f" until {expires.isoformat()}" if expires else " no expiry")
    else:
        action = "owner.pro_revoke"
        detail = f"user {target.id}"
    audit(db, actor.id, action, request, detail)
    db.commit()
    db.refresh(target)
    return {"ok": True, "id": target.id, **pro_service.pro_payload(target),
            "pro_expires_at": target.pro_expires_at.isoformat() if target.pro_expires_at else None}
