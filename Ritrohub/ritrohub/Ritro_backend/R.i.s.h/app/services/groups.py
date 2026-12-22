"""Upload groups: only approved teams may upload (release 79).

The owner's ask: uploads must not be open. A signed-in account registers its group or
team (name and an optional link/description), an admin/owner approves or rejects it, and
only members of an approved group (or site staff) may use the upload and publish
endpoints. The account sees a clear step-by-step state:

  1. no group yet      -> submit the group form
  2. pending approval  -> wait for an admin
  3. approved          -> can upload
  4. rejected          -> the note is shown and the group can be submitted again

Everything here is plain Python except the two tiny membership queries, so the rules
are unit-testable without a database.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone


GROUP_STATUSES = ("pending", "approved", "rejected")
GROUP_STATUS_LABELS_FA = {
    "pending": "در انتظار تأیید",
    "approved": "تأییدشده",
    "rejected": "ردشده",
}
NAME_MIN, NAME_MAX = 3, 80
DESCRIPTION_MAX = 500
LINK_MAX = 500
MEMBERS_MAX = 50

_TAG_RE = re.compile(r"<[^>]{0,200}>")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LINK_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)

MESSAGE_NAME = "نام گروه باید بین ۳ تا ۸۰ حرف باشد."
MESSAGE_DESC = "توضیح گروه حداکثر ۵۰۰ حرف است."
MESSAGE_LINK = "لینک گروه باید با http یا https شروع بشه و درست باشه."
MESSAGE_TAG = "متن گروه نباید تگ HTML داشته باشد."


def _clean(value, limit: int) -> str:
    text = _CONTROL_RE.sub(" ", str(value or ""))
    text = " ".join(text.split())
    if _TAG_RE.search(text):
        raise ValueError(MESSAGE_TAG)
    return text[:limit].strip()


def normalize_group_payload(data: dict) -> dict:
    """Validate the register-group form; raises ValueError with a Persian message."""
    name = _clean(data.get("name"), NAME_MAX)
    if len(name) < NAME_MIN:
        raise ValueError(MESSAGE_NAME)
    description = _clean(data.get("description"), DESCRIPTION_MAX)
    link = str(data.get("link") or "").strip()[:LINK_MAX]
    if link and not _LINK_RE.match(link):
        raise ValueError(MESSAGE_LINK)
    return {"name": name, "description": description, "link": link}


def _iso(value) -> str:
    if not value:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def membership_for(db, user_id: int) -> list[tuple[UploadGroup, UploadGroupMember]]:
    """Every (group, membership) row for one account, newest first."""
    from app.models import UploadGroup, UploadGroupMember
    if not user_id:
        return []
    try:
        return (db.query(UploadGroup, UploadGroupMember)
                  .join(UploadGroupMember, UploadGroupMember.group_id == UploadGroup.id)
                  .filter(UploadGroupMember.user_id == int(user_id))
                  .order_by(UploadGroup.id.desc())
                  .all())
    except Exception:
        return []


def can_upload(user, db) -> bool:
    """Staff may always upload; anyone else needs membership of an approved group."""
    if user is None:
        return False
    from app.services.roles import has_capability
    try:
        if has_capability(user, "publish_listings", db):
            return True
    except Exception:
        pass
    from app.models import UploadGroup, UploadGroupMember
    if not getattr(user, "id", None):
        return False
    try:
        row = (db.query(UploadGroupMember.id)
                 .join(UploadGroup, UploadGroup.id == UploadGroupMember.group_id)
                 .filter(UploadGroupMember.user_id == int(user.id),
                         UploadGroup.status == "approved")
                 .first())
        return row is not None
    except Exception:
        return False


def is_group_leader(db, group: UploadGroup, user_id: int) -> bool:
    from app.models import UploadGroupMember
    if not group or not user_id:
        return False
    try:
        member = (db.query(UploadGroupMember)
                    .filter(UploadGroupMember.group_id == group.id,
                            UploadGroupMember.user_id == int(user_id))
                    .first())
        return bool(member and member.role == "leader")
    except Exception:
        return False


def group_payload(db, group: UploadGroup, *, include_members: bool = True) -> dict:
    members: list[dict] = []
    if include_members and group and group.id:
        try:
            from app.models import UploadGroupMember, User
            rows = (db.query(UploadGroupMember, User)
                      .join(User, User.id == UploadGroupMember.user_id)
                      .filter(UploadGroupMember.group_id == group.id)
                      .order_by(UploadGroupMember.id.asc())
                      .all())
            for member, user in rows:
                members.append({
                    "user_id": user.id,
                    "username": user.username,
                    "display_name": user.display_name or user.username,
                    "role": member.role,
                })
        except Exception:
            members = []
    from app.services import profiles as profile_service
    return {
        "id": group.id,
        "name": group.name,
        "description": group.description or "",
        "link": group.link or "",
        "status": group.status,
        "status_label": GROUP_STATUS_LABELS_FA.get(group.status, group.status),
        "moderation_note": group.moderation_note or "",
        "reviewed_at": _iso(group.reviewed_at),
        "created_at": _iso(group.created_at),
        "appearance": profile_service.public_group_appearance(
            getattr(group, "profile_appearance", None)),
        "page_url": f"/group/{group.id}",
        "members": members,
    }


def _current_group_row(db, user) -> UploadGroup | None:
    """The group that decides this account's state: approved > pending > rejected > own."""
    if not user or not getattr(user, "id", None):
        return None
    membership = membership_for(db, user.id)
    for group, _member in membership:
        if group.status == "approved":
            return group
    for group, _member in membership:
        if group.status == "pending":
            return group
    # A rejected group only counts when this account owns it; members of someone else's
    # rejected group are simply free to register their own group.
    for group, _member in membership:
        if group.status == "rejected" and group.created_by_id == user.id:
            return group
    return None


def group_state(db, user) -> dict:
    """The step-by-step upload state for one signed-in account."""
    if user is None:
        return {
            "state": "guest",
            "can_upload": False,
            "is_staff": False,
            "group": None,
            "step": 0,
            "steps": [],
            "message": "برای ثبت گروه و بارگذاری اول وارد حساب شو.",
        }
    from app.services.roles import has_capability
    try:
        staff = bool(has_capability(user, "publish_listings", db))
    except Exception:
        staff = False
    group = _current_group_row(db, user)
    if staff and not group:
        return {
            "state": "staff",
            "can_upload": True,
            "is_staff": True,
            "group": None,
            "step": 3,
            "steps": _steps(3),
            "message": "حساب تیم سایت هستی؛ اجازهٔ بارگذاری داری.",
        }
    if group is None:
        return {
            "state": "none",
            "can_upload": False,
            "is_staff": staff,
            "group": None,
            "step": 1,
            "steps": _steps(1),
            "message": "هنوز گروهی ثبت نکردی. اول اسم گروه و مشخصاتش را ثبت کن تا مدیر بررسی کند.",
        }
    can = staff or group.status == "approved"
    step = {"approved": 3, "pending": 2, "rejected": 1}.get(group.status, 1)
    if group.status == "approved":
        message = "گروه‌ت تأیید شده و می‌تونی بارگذاری کنی."
    elif group.status == "pending":
        message = "گروه‌ت ثبت شد و در انتظار تأیید مدیر است؛ تا تأیید نشه بارگذاری ممکن نیست."
    else:
        message = "گروه‌ت رد شد. علتش را ببین و گروه را دوباره ثبت کن."
    return {
        "state": group.status if group.status != "approved" else "approved",
        "can_upload": bool(can),
        "is_staff": staff,
        "group": group_payload(db, group, include_members=True),
        "step": step,
        "steps": _steps(step),
        "message": message,
    }


def _steps(current: int) -> list[dict]:
    defs = [
        (1, "ثبت گروه", "اسم گروه و مشخصاتش را ثبت کن"),
        (2, "تأیید مدیر", "مدیر گروه را بررسی و تأیید می‌کند"),
        (3, "بارگذاری", "عضوهای گروه تأییدشده می‌توانند مطلب بارگذاری کنند"),
    ]
    return [
        {"n": n, "label": label, "hint": hint,
         "done": n < current, "active": n == current}
        for n, label, hint in defs
    ]


def admin_group_filters(status: str = "") -> str:
    wanted = str(status or "").strip().lower()
    return wanted if wanted in (*GROUP_STATUSES, "all") else "pending"
