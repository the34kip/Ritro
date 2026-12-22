"""Tokens for the Windows launcher and other trusted programs.

The owner's ask: the launcher must be able to sign in to the site account. A token is a
32-byte urlsafe random string shown once at creation; only its sha256 hex digest is stored,
plus the first eight characters as a label. Lookup accepts ``Authorization: Bearer <token>``.
Tokens default to 180 days, can be revoked at any time from /account, and never open admin
routes (those keep requiring the session cookie).
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import ApiToken, User

TOKEN_BYTES = 32
PREFIX_LEN = 8
DEFAULT_DAYS = 180
MAX_DAYS = 365
MAX_ACTIVE_PER_USER = 20
TOUCH_SECONDS = 60
ALL_SCOPES = ("read", "rate", "comment", "favourite", "report")
DEFAULT_SCOPES = list(ALL_SCOPES)
# The dedicated Pally ops account may carry this scope. It is never offered in the account
# page's scope list and never included in DEFAULT_SCOPES; only scripts/manage_ops.py
# init-pally issues a token with it. A token with ``ops`` may call /api/pally/ops for an
# admin/owner account; ordinary user tokens still never reach admin routes.
OPS_SCOPE = "ops"
OPS_SCOPES = (OPS_SCOPE, "read")
KNOWN_SCOPES = ALL_SCOPES + (OPS_SCOPE,)


class TokenError(ValueError):
    """A refusal with a Persian line the account page can show as it is."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def clean_name(name: str) -> str:
    text = " ".join(str(name or "").split())
    if not text:
        raise TokenError("اسم دستگاه رو بنویس؛ مثلاً «لپ‌تاپ ویندوز».")
    if len(text) > 40:
        raise TokenError("اسم دستگاه حداکثر ۴۰ حرف می‌تونه باشه.")
    return text


def normalize_scopes(scopes) -> list[str]:
    if not scopes:
        return list(DEFAULT_SCOPES)
    wanted = [str(s).strip().lower() for s in scopes if str(s).strip()]
    picked = [s for s in KNOWN_SCOPES if s in set(wanted)]
    return picked or list(DEFAULT_SCOPES)


def has_scope(row, scope: str) -> bool:
    """True when a token row carries the named scope (pure, used by auth checks)."""
    return bool(row is not None and scope in set(getattr(row, "scopes", None) or []))


def create_token(db: Session, user: User, name: str, days: int = DEFAULT_DAYS,
                 scopes=None) -> tuple[str, ApiToken]:
    """Create one token and return (plain_token, row). The plain value is never stored."""
    label = clean_name(name)
    try:
        lifetime = int(days if days is not None else DEFAULT_DAYS)
    except (TypeError, ValueError):
        lifetime = DEFAULT_DAYS
    lifetime = max(1, min(lifetime, MAX_DAYS))
    active = (db.query(ApiToken)
                .filter(ApiToken.user_id == user.id,
                        ApiToken.revoked_at.is_(None),
                        (ApiToken.expires_at.is_(None)) | (ApiToken.expires_at > _now()))
                .count())
    if active >= MAX_ACTIVE_PER_USER:
        raise TokenError("تعداد توکن‌های فعال به سقف رسیده؛ یکی از توکن‌های قدیمی رو لغو کن.")
    raw = new_token()
    now = _now()
    row = ApiToken(
        user_id=user.id,
        name=label,
        token_hash=hash_token(raw),
        prefix=raw[:PREFIX_LEN],
        scopes=normalize_scopes(scopes),
        created_at=now,
        expires_at=now + timedelta(days=lifetime),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return raw, row


def lookup(db: Session, raw: str) -> ApiToken | None:
    """Find a live token row by its plain value, or None."""
    token = str(raw or "").strip()
    if not token:
        return None
    row = db.query(ApiToken).filter(ApiToken.token_hash == hash_token(token)).first()
    if not row or row.revoked_at is not None:
        return None
    expires = _as_utc(row.expires_at)
    if expires is not None and expires <= _now():
        return None
    return row


def touch(db: Session, row: ApiToken) -> None:
    """Move last_used_at, at most once a minute so a busy launcher writes rarely."""
    now = _now()
    last = _as_utc(row.last_used_at)
    if last is not None and (now - last).total_seconds() < TOUCH_SECONDS:
        return
    row.last_used_at = now
    try:
        db.commit()
    except Exception:
        db.rollback()


def authenticate(db: Session, raw: str) -> User | None:
    row = lookup(db, raw)
    if row is None:
        return None
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        return None
    touch(db, row)
    return user


def revoke(db: Session, user_id: int, token_id: int) -> ApiToken | None:
    row = db.query(ApiToken).filter(ApiToken.id == token_id, ApiToken.user_id == user_id).first()
    if row is None:
        return None
    if row.revoked_at is None:
        row.revoked_at = _now()
        db.commit()
        db.refresh(row)
    return row


def list_for_user(db: Session, user_id: int) -> list[ApiToken]:
    return (db.query(ApiToken)
              .filter(ApiToken.user_id == user_id)
              .order_by(ApiToken.created_at.desc(), ApiToken.id.desc())
              .all())


def status_of(row: ApiToken) -> str:
    if row.revoked_at is not None:
        return "revoked"
    expires = _as_utc(row.expires_at)
    if expires is not None and expires <= _now():
        return "expired"
    return "active"


def payload(row: ApiToken) -> dict:
    def iso(value):
        value = _as_utc(value)
        return value.isoformat() if value else None

    return {
        "id": row.id,
        "name": row.name or "",
        "prefix": row.prefix or "",
        "scopes": list(row.scopes or []),
        "created_at": iso(row.created_at),
        "last_used_at": iso(row.last_used_at),
        "expires_at": iso(row.expires_at),
        "revoked_at": iso(row.revoked_at),
        "status": status_of(row),
    }
