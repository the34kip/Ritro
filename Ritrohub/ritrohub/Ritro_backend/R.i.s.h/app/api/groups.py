"""Upload group registration and admin approval (release 79).

A signed-in account registers its group/team (name, optional description and link). An
admin or owner approves or rejects it in /admin/groups. Only members of an approved
group (or site staff) may upload; both the upload endpoints and this screen read the
same ``app.services.groups`` state machine.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user, optional_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import UploadGroup, UploadGroupMember, User
from app.services import groups as group_service
from app.services import image_mirror, profiles, webp_media
from app.services.accounts import audit

router = APIRouter(prefix="/api", tags=["upload groups"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin upload groups"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean_note(value) -> str:
    text = " ".join(str(value or "").split())
    return text[:500]


def _submitter_label(db: Session, user_id: int | None) -> str:
    if not user_id:
        return ""
    user = db.get(User, int(user_id))
    if not user:
        return ""
    return user.display_name or user.username


def _admin_group_payload(db: Session, group: UploadGroup) -> dict:
    payload = group_service.group_payload(db, group, include_members=True)
    payload["created_by"] = _submitter_label(db, group.created_by_id)
    payload["created_by_id"] = group.created_by_id
    payload["reviewed_by"] = _submitter_label(db, group.reviewed_by_id)
    return payload


class GroupIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=500)
    link: str = Field(default="", max_length=500)


class MemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    username: str = Field(default="", min_length=1, max_length=64)


class GroupModerateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: str = Field(default="", max_length=16)
    note: str = Field(default="", max_length=500)


def _name_taken(db: Session, name: str, *, except_id: int | None = None) -> bool:
    query = db.query(UploadGroup).filter(UploadGroup.name == name)
    if except_id is not None:
        query = query.filter(UploadGroup.id != int(except_id))
    return query.first() is not None


def _leader_group(db: Session, group_id: int, user: User) -> UploadGroup:
    group = db.get(UploadGroup, int(group_id))
    if not group:
        raise HTTPException(status_code=404, detail="این گروه پیدا نشد.")
    from app.services.roles import has_capability
    staff = False
    try:
        staff = has_capability(user, "publish_listings", db)
    except Exception:
        staff = False
    if not staff and not group_service.is_group_leader(db, group, user.id):
        raise HTTPException(status_code=403, detail="فقط سرگروه می‌تواند عضوها را تغییر دهد.")
    return group


@router.get("/upload-groups/me")
def my_upload_group(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The step-by-step upload state for the signed-in account."""
    state = group_service.group_state(db, actor)
    state["ok"] = True
    return state


@router.get("/upload-groups")
def list_approved_groups(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Approved groups (for joining instructions) and this account's own state."""
    rows = (db.query(UploadGroup)
              .filter(UploadGroup.status == "approved")
              .order_by(UploadGroup.name.asc()).limit(100).all())
    items = []
    for group in rows:
        payload = group_service.group_payload(db, group, include_members=False)
        payload["members_count"] = (db.query(UploadGroupMember.id)
                                       .filter(UploadGroupMember.group_id == group.id).count())
        items.append(payload)
    return {"items": items, "me": group_service.group_state(db, actor)}


@router.post("/upload-groups", status_code=201)
def create_upload_group(data: GroupIn, request: Request,
                        actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Register a group/team for admin approval (or resubmit a rejected one)."""
    limiter.check(request, bucket="upload-group-create", limit=8, window_seconds=3600)
    try:
        clean = group_service.normalize_group_payload(data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    current = group_service.group_state(db, actor)
    existing = current.get("group") if isinstance(current.get("group"), dict) else None
    if existing and existing.get("status") in {"pending", "approved"}:
        if existing.get("status") == "pending":
            raise HTTPException(status_code=409, detail="گروه‌ت همین حالا در انتظار تأیید است.")
        raise HTTPException(status_code=409, detail="گروه‌ت تأیید شده و نیازی به ثبت دوباره نیست.")
    if existing and existing.get("status") == "rejected" and existing.get("id"):
        group = db.get(UploadGroup, int(existing["id"]))
        if group and group.created_by_id == actor.id:
            if _name_taken(db, clean["name"], except_id=group.id):
                raise HTTPException(status_code=409, detail="این اسم گروه قبلاً ثبت شده.")
            group.name = clean["name"]
            group.description = clean["description"]
            group.link = clean["link"]
            group.status = "pending"
            group.moderation_note = ""
            group.reviewed_by_id = None
            group.reviewed_at = None
            group.updated_at = _now()
            audit(db, actor.id, "upload_group.resubmitted", request, f"group {group.id}")
            db.commit()
            db.refresh(group)
            return {"ok": True, "group": group_service.group_payload(db, group),
                    "me": group_service.group_state(db, actor),
                    "message": "گروه دوباره برای بررسی فرستاده شد."}
    if _name_taken(db, clean["name"]):
        raise HTTPException(status_code=409, detail="این اسم گروه قبلاً ثبت شده.")
    group = UploadGroup(
        name=clean["name"],
        description=clean["description"],
        link=clean["link"],
        created_by_id=actor.id,
        status="pending",
    )
    db.add(group)
    db.flush()
    db.add(UploadGroupMember(group_id=group.id, user_id=actor.id, role="leader"))
    audit(db, actor.id, "upload_group.created", request, f"group {group.id}")
    db.commit()
    db.refresh(group)
    return {"ok": True, "group": group_service.group_payload(db, group),
            "me": group_service.group_state(db, actor),
            "message": "گروه ثبت شد و رفت برای تأیید مدیر."}


@router.get("/groups/{group_id}")
def public_group_page(group_id: int, user: User | None = Depends(optional_user),
                      db: Session = Depends(get_db)):
    """The public page of one approved upload group: look, description and members.

    Never exposes emails; the leader flag tells the page whether this account may edit.
    """
    group = db.get(UploadGroup, int(group_id))
    if not group or group.status != "approved":
        raise HTTPException(status_code=404, detail="این گروه پیدا نشد.")
    members: list[dict] = []
    try:
        rows = (db.query(UploadGroupMember, User)
                  .join(User, User.id == UploadGroupMember.user_id)
                  .filter(UploadGroupMember.group_id == group.id)
                  .order_by(UploadGroupMember.id.asc()).all())
        for member, account in rows:
            members.append({
                "user_id": account.id,
                "username": account.username,
                "display_name": account.display_name or account.username,
                "role": member.role,
                "public_id": account.public_id,
            })
    except Exception:
        members = []
    is_leader = bool(user and group_service.is_group_leader(db, group, user.id))
    return {
        "id": group.id,
        "name": group.name,
        "description": group.description or "",
        "link": group.link or "",
        "created_at": group.created_at.isoformat() if group.created_at else "",
        "appearance": profiles.public_group_appearance(getattr(group, "profile_appearance", None)),
        "members": members,
        "members_count": len(members),
        "is_leader": is_leader,
        "can_edit": is_leader,
        "options": profiles.palette_options(),
    }


class GroupAppearanceIn(BaseModel):
    """Release 81: the group owner's edits to the group page (partial patch)."""
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, max_length=profiles.DESCRIPTION_MAX)
    logo: str | None = Field(default=None, max_length=1024)
    banner: str | None = Field(default=None, max_length=1024)
    accent: str | None = Field(default=None, max_length=9)
    background: str | None = Field(default=None, max_length=9)


GROUP_IMAGE_BYTES = 1 * 1024 * 1024


@router.patch("/upload-groups/{group_id}/appearance")
def update_group_appearance(group_id: int, data: GroupAppearanceIn, request: Request,
                            actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The group leader edits description, logo, banner and colours of the group page."""
    limiter.check(request, bucket="group-appearance", limit=120, window_seconds=3600,
                  key=f"user:{actor.id}")
    group = _leader_group(db, group_id, actor)
    existing = dict(group.profile_appearance) if isinstance(group.profile_appearance, dict) else {}
    merged = dict(existing)
    for key in data.model_fields_set:
        if key != "description":
            merged[key] = getattr(data, key)
    try:
        clean = profiles.normalize_group_appearance(merged)
        description = (profiles.clean_group_description(data.description)
                       if "description" in data.model_fields_set else group.description)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    for key in ("logo", "banner"):
        if clean and clean.get(key):
            clean[key] = image_mirror.mirror_optional(clean[key]) or clean[key]
    group.profile_appearance = clean or None
    group.description = description or ""
    group.updated_at = _now()
    audit(db, actor.id, "upload_group.appearance", request,
          f"group {group.id} keys {','.join(sorted(clean.keys())) if clean else 'cleared'}")
    db.commit()
    db.refresh(group)
    return {"ok": True, "group": group_service.group_payload(db, group),
            "message": "ظاهر گروه ذخیره شد."}


@router.post("/upload-groups/{group_id}/image")
async def upload_group_image(group_id: int, request: Request, file: UploadFile = File(...),
                             kind: str = Form("logo"), actor: User = Depends(current_user),
                             db: Session = Depends(get_db)):
    """Upload a group logo or banner as WebP under /data/uploads/groups (leader only)."""
    limiter.check(request, bucket="group-image", limit=40, window_seconds=3600,
                  key=f"user:{actor.id}")
    group = _leader_group(db, group_id, actor)
    kind = str(kind or "logo").strip().lower()
    if kind not in {"logo", "banner"}:
        raise HTTPException(status_code=422, detail="نوع تصویر باید logo یا banner باشد.")
    raw = await file.read(GROUP_IMAGE_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="فایل تصویر خالی است.")
    if len(raw) > GROUP_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="حجم تصویر باید حداکثر ۴ مگابایت باشد.")
    try:
        width, height = webp_media.image_size(raw)
        if width * height > 24_000_000:
            raise HTTPException(status_code=413, detail="ابعاد تصویر بیش از حد بزرگ است.")
        max_side = webp_media.AVATAR_MAX_SIDE if kind == "logo" else webp_media.BANNER_MAX_SIDE
        converted = webp_media.to_webp(raw, max_side=max_side)
    except webp_media.ImageConvertError:
        raise HTTPException(status_code=415, detail="فایل تصویر معتبر نیست.") from None
    root = Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / profiles.GROUP_IMAGE_DIR
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{converted.extension}"
    (root / name).write_bytes(converted.data)
    url = f"/data/uploads/{profiles.GROUP_IMAGE_DIR}/{name}"
    audit(db, actor.id, "upload_group.image", request, f"group {group.id} {kind} {name}")
    db.commit()
    return {"ok": True, "kind": kind, "image_url": url,
            "width": converted.width, "height": converted.height,
            "bytes": len(converted.data)}


@router.post("/upload-groups/{group_id}/members")
def add_group_member(group_id: int, data: MemberIn, request: Request,
                     actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The group leader adds an existing account to the group by its username."""
    group = _leader_group(db, group_id, actor)
    username = str(data.username or "").strip().lstrip("@").lower()
    if not username:
        raise HTTPException(status_code=422, detail="نام کاربری را وارد کن.")
    target = (db.query(User)
                .filter((User.username.ilike(username)) | (User.email.ilike(username)))
                .first())
    if not target or not target.is_active:
        raise HTTPException(status_code=404, detail="حسابی با این نام کاربری پیدا نشد.")
    exists = (db.query(UploadGroupMember)
                .filter(UploadGroupMember.group_id == group.id,
                        UploadGroupMember.user_id == target.id).first())
    if exists:
        return {"ok": True, "already": True, "group": group_service.group_payload(db, group),
                "message": "این حساب از قبل عضو گروه است."}
    count = db.query(UploadGroupMember.id).filter(UploadGroupMember.group_id == group.id).count()
    if count >= group_service.MEMBERS_MAX:
        raise HTTPException(status_code=422, detail="ظرفیت گروه پر است.")
    other = (db.query(UploadGroupMember)
               .join(UploadGroup, UploadGroup.id == UploadGroupMember.group_id)
               .filter(UploadGroupMember.user_id == target.id,
                       UploadGroup.status == "approved").first())
    if other:
        raise HTTPException(status_code=409, detail="این حساب از قبل عضو یک گروه تأییدشده است.")
    db.add(UploadGroupMember(group_id=group.id, user_id=target.id, role="member"))
    audit(db, actor.id, "upload_group.member_add", request,
          f"group {group.id} user {target.id}")
    db.commit()
    return {"ok": True, "group": group_service.group_payload(db, group),
            "message": f"«{target.display_name or target.username}» به گروه اضافه شد."}


@router.delete("/upload-groups/{group_id}/members/{user_id}")
def remove_group_member(group_id: int, user_id: int, request: Request,
                        actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """The leader removes a member, or a member leaves the group themselves."""
    group = db.get(UploadGroup, int(group_id))
    if not group:
        raise HTTPException(status_code=404, detail="این گروه پیدا نشد.")
    is_leader = group_service.is_group_leader(db, group, actor.id)
    if not is_leader and int(user_id) != int(actor.id):
        raise HTTPException(status_code=403, detail="فقط سرگروه می‌تواند عضوها را بردارد.")
    member = (db.query(UploadGroupMember)
                .filter(UploadGroupMember.group_id == group.id,
                        UploadGroupMember.user_id == int(user_id)).first())
    if not member:
        raise HTTPException(status_code=404, detail="این عضو در گروه نیست.")
    if member.role == "leader" and int(user_id) == int(actor.id) and group.created_by_id == actor.id:
        other_leader = (db.query(UploadGroupMember)
                          .filter(UploadGroupMember.group_id == group.id,
                                  UploadGroupMember.role == "leader",
                                  UploadGroupMember.id != member.id).first())
        if other_leader is None:
            raise HTTPException(status_code=422,
                                detail="سرگروه نمی‌تواند خودش را بدون جانشین از گروه بردارد.")
    db.delete(member)
    audit(db, actor.id, "upload_group.member_remove", request,
          f"group {group.id} user {user_id}")
    db.commit()
    return {"ok": True, "message": "عضو از گروه برداشته شد.",
            "me": group_service.group_state(db, actor)}


# --- admin / owner: the groups queue ------------------------------------------------

@admin_router.get("/groups")
def admin_groups(status: str = "pending", actor: User = Depends(admin_user),
                 db: Session = Depends(get_db)):
    """Groups waiting for approval (or filtered by status) with counts."""
    wanted = group_service.admin_group_filters(status)
    query = db.query(UploadGroup)
    if wanted != "all":
        query = query.filter(UploadGroup.status == wanted)
    rows = query.order_by(UploadGroup.id.desc()).limit(200).all()
    counts = {key: 0 for key in ("pending", "approved", "rejected")}
    for key, count in (db.query(UploadGroup.status, func.count(UploadGroup.id))
                         .group_by(UploadGroup.status).all()):
        if key in counts:
            counts[key] = int(count)
    return {"items": [_admin_group_payload(db, row) for row in rows],
            "counts": counts, "status": wanted,
            "total": sum(counts.values())}


@admin_router.post("/groups/{group_id}/moderate")
def moderate_group(group_id: int, data: GroupModerateIn, request: Request,
                   actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Approve or reject one group; the note is shown to the account when rejected."""
    action = str(data.action or "").strip().lower()
    if action not in {"approve", "reject"}:
        raise HTTPException(status_code=422, detail="عملیات باید approve یا reject باشد.")
    group = db.get(UploadGroup, int(group_id))
    if not group:
        raise HTTPException(status_code=404, detail="این گروه پیدا نشد.")
    note = _clean_note(data.note)
    if action == "reject" and not note:
        raise HTTPException(status_code=422, detail="برای رد کردن گروه، دلیلش را بنویس.")
    group.status = "approved" if action == "approve" else "rejected"
    group.moderation_note = note
    group.reviewed_by_id = actor.id
    group.reviewed_at = _now()
    group.updated_at = _now()
    audit(db, actor.id, "admin.upload_group_approve" if action == "approve"
          else "admin.upload_group_reject", request, f"group {group.id}")
    db.commit()
    db.refresh(group)
    return {"ok": True, "group": _admin_group_payload(db, group),
            "message": "گروه تأیید شد." if action == "approve" else "گروه رد شد."}
