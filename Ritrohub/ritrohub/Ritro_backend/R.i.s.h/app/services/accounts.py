"""Shared account helpers: audit log, public payload, unique usernames, sign-in methods."""
import secrets
from datetime import datetime, timezone
from fastapi import Request
from sqlalchemy.orm import Session
from app.models import User, AuditLog, AdminEmailAllowlist, SessionToken
from app.core.config import settings
from app.services.phone import mask_phone

from app.services.roles import ROLES, role_label  # noqa: F401  (one vocabulary, imported here)
from app.services import pro as pro_service

STAFF_NOTE = "Publishing is staff work: member submissions were removed in R1-lite13."

def configured_owner_github_id() -> str:
    return str(settings.owner_github_id or "").strip()

def is_configured_owner_github_id(github_id: str | int | None) -> bool:
    return bool(
        settings.owner_provider.strip().lower() == "github"
        and github_id is not None
        and str(github_id).strip() == configured_owner_github_id()
    )

def is_verified_owner_candidate(user: User) -> bool:
    """Owner proof comes only from the server-verified GitHub numeric identity."""
    return bool(is_configured_owner_github_id(user.github_id))


def reconcile_owner_identity(db: Session, request: Request = None, preferred_user: User | None = None) -> User | None:
    """Enforce the single configured GitHub owner identity inside the current transaction.

    The GitHub numeric ID is the only source of truth. Any legacy/manual owner role
    without the configured GitHub identity is demoted, and at most one account keeps
    the owner role.
    """
    if settings.owner_provider.strip().lower() != "github":
        return None
    owner_id = configured_owner_github_id()
    if not owner_id:
        return None
    target = preferred_user if preferred_user and str(preferred_user.github_id or "") == owner_id else None
    if target is None:
        target = db.query(User).filter(User.github_id == owner_id).first()
    owners = db.query(User).filter(User.role == "owner").all()
    for owner in owners:
        if target is None or owner.id != target.id:
            old_role = owner.role
            owner.role = "member"
            db.query(SessionToken).filter(SessionToken.user_id == owner.id).delete(synchronize_session=False)
            audit(db, owner.id, "security.owner_demoted", request, f"invalid owner role {old_role}; configured GitHub ID={owner_id}")
    if target is not None and target.role != "owner":
        old_role = target.role
        target.role = "owner"
        audit(db, target.id, "owner.provisioned.github", request, f"github_id={owner_id}; {old_role} -> owner")
    return target

def client_ip(request: Request) -> str:
    return (request.client.host if request.client else "")[:64]


def audit(db: Session, user_id, action: str, request: Request = None, detail: str = "") -> None:
    """Add (not commit) a security event; the caller's commit stores it together with the change."""
    db.add(AuditLog(user_id=user_id, action=action[:48], detail=detail[:300], ip=client_ip(request) if request else ""))


def sign_in_methods(user: User) -> list:
    out = []
    if user.password_hash and user.email: out.append("password")
    if user.steam_id: out.append("steam")
    if user.google_sub: out.append("google")
    if user.github_id: out.append("github")
    if user.phone and user.phone_verified: out.append("phone")
    return out


def account_payload(user: User) -> dict:
    from app.services import profiles as profile_service
    from app.services import urls as site_urls
    appearance = profile_service.public_user_appearance(getattr(user, "profile_appearance", None))
    return {"id": user.id, "public_id": user.public_id, "profile_url": site_urls.member_path(user.public_id), "email": user.email, "username": user.username, "display_name": user.display_name,
            "role": user.role, "is_trusted": bool(getattr(user, "is_trusted", False)),
            "is_pro": pro_service.is_pro(user),
            "pro_expires_at": (user.pro_expires_at.isoformat() if getattr(user, "pro_expires_at", None) else None),
            "comment_muted": bool(getattr(user, "comment_muted", False)),
            "email_verified": user.email_verified,
            "created_at": user.created_at.isoformat() if user.created_at else "",
            "profile_appearance": appearance,
            "avatar_url": appearance.get("avatar") or user.google_avatar_url or user.github_avatar_url or user.steam_avatar_url or "",
            "level": max(1, int(getattr(user, "level", 1) or 1)),
            "show_level": bool(getattr(user, "show_level", True)),
            "google": {"linked": True, "email": user.google_email} if user.google_sub else {"linked": False},
            "github": {"linked": True, "username": user.github_username, "profile_url": user.github_profile_url} if user.github_id else {"linked": False},
            "steam": {"linked": bool(user.steam_id), "id": user.steam_id, "persona": user.steam_persona,
                      "profile_url": user.steam_profile_url} if user.steam_id else {"linked": False},
            "phone": {"linked": bool(user.phone and user.phone_verified), "masked": mask_phone(user.phone or "")},
            "has_password": bool(user.password_hash), "sign_in_methods": sign_in_methods(user)}


def unique_username(db: Session, base: str) -> str:
    base = "".join(ch for ch in base if ch.isalnum() or ch == "_")[:24] or "user"
    name = base.lower()
    while db.query(User.id).filter(User.username == name).first():
        name = f"{base.lower()}_{secrets.token_hex(2)}"
    return name


def touch_login(user: User) -> None:
    user.last_login_at = datetime.now(timezone.utc)


def is_allowlisted_admin_email(db: Session, email: str | None) -> bool:
    normalized = (email or "").strip().lower()
    if not normalized:
        return False
    return db.query(AdminEmailAllowlist.id).filter(AdminEmailAllowlist.email == normalized).first() is not None

def provision_allowlisted_admin(db: Session, user: User, request: Request = None) -> bool:
    """Grant admin only when the account's email is already verified and explicitly allowlisted by an owner."""
    if not user.email_verified or not is_allowlisted_admin_email(db, user.email) or user.role == "owner":
        return False
    if user.role != "admin":
        old_role = user.role
        user.role = "admin"
        audit(db, user.id, "owner.admin_auto_grant", request, f"verified allowlisted email; {old_role} -> admin")
        return True
    return False
