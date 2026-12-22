"""Site-wide maintenance mode (release 118).

While maintenance is on, only these visitors get through the gate:

  * an admin/owner signed in with the ``ritro_session`` cookie,
  * a browser holding the bypass cookie ``ritro_maint`` (set once by opening any page
    with ``?maint_key=<key>``),
  * a request with the ``X-Maintenance-Key`` header (scripts and tests),
  * a loopback request whose Host is localhost (direct access on the server).

The state is the ``app_settings`` row ``maintenance_mode`` ("on"/"off"); the environment
variable ``MAINTENANCE_MODE=on|off`` overrides it when set. Toggle it from
``POST /api/admin/maintenance`` (admin cookie) or ``scripts/maintenance_toggle.py``.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import digest_token
from app.models import AppSetting, SessionToken, User

SETTING_KEY = "maintenance_mode"
BYPASS_COOKIE = "ritro_maint"
BYPASS_HEADER = "X-Maintenance-Key"
BYPASS_QUERY = "maint_key"
SESSION_COOKIE = "ritro_session"
STAFF_ROLES = {"admin", "owner"}
_ON = {"1", "true", "on", "yes", "روشن", "فعال"}
_OFF = {"0", "false", "off", "no", "خیر", "خاموش", "غیرفعال"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def parse_state(value) -> bool | None:
    if isinstance(value, bool):
        return value
    text = str(value if value is not None else "").strip().lower()
    if text in _ON:
        return True
    if text in _OFF:
        return False
    return None


def env_state() -> str | None:
    raw = str(os.getenv("MAINTENANCE_MODE") or "").strip().lower()
    parsed = parse_state(raw)
    if parsed is None:
        return None
    return "on" if parsed else "off"


def db_state(db: Session) -> str:
    row = db.get(AppSetting, SETTING_KEY)
    parsed = parse_state(row.value if row else "")
    return "on" if parsed else "off"


def is_enabled(db: Session) -> bool:
    env = env_state()
    if env is not None:
        return env == "on"
    return db_state(db) == "on"


def set_enabled(db: Session, enabled: bool, actor: User | None = None) -> dict:
    row = db.get(AppSetting, SETTING_KEY)
    if row is None:
        row = AppSetting(key=SETTING_KEY, value="")
        db.add(row)
    row.value = "on" if enabled else "off"
    if actor is not None:
        row.updated_by = getattr(actor, "id", None)
    row.updated_at = _now()
    db.commit()
    return {"enabled": bool(enabled), "state": row.value, "env": env_state() or "auto"}


def bypass_key() -> str:
    explicit = str(os.getenv("MAINTENANCE_BYPASS_KEY") or "").strip()
    if explicit:
        return explicit
    return hmac.new(str(settings.secret_key).encode("utf-8"),
                    b"ritro-maintenance-bypass", hashlib.sha256).hexdigest()[:32]


def _valid_key(value: str | None) -> bool:
    if not value:
        return False
    return hmac.compare_digest(str(value), bypass_key())


def _admin_from_session(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    row = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(raw_token)).first()
    if row is None:
        return None
    now = _now()
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires <= now:
        return None
    idle_days = max(1, int(getattr(settings, "session_idle_days", 120)))
    last = row.last_seen_at or row.created_at
    if last is not None:
        last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
        if last < now - timedelta(days=idle_days):
            return None
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    return user if user.role in STAFF_ROLES else None


def admin_for_request(db: Session, request: Request) -> User | None:
    return _admin_from_session(db, request.cookies.get(SESSION_COOKIE))


def has_bypass(db: Session, request: Request) -> bool:
    if _valid_key(request.query_params.get(BYPASS_QUERY)):
        return True
    if _valid_key(request.headers.get(BYPASS_HEADER)):
        return True
    if _valid_key(request.cookies.get(BYPASS_COOKIE)):
        return True
    return admin_for_request(db, request) is not None


def is_local_request(request: Request) -> bool:
    """A loopback request that did not come through a proxy (Host is localhost)."""
    client = (request.client.host if request.client else "") or ""
    host = (request.headers.get("host") or "").split(":")[0].strip("[]").lower()
    proxied = any(request.headers.get(name) for name in ("x-forwarded-for", "x-real-ip", "x-forwarded-host"))
    return client in {"127.0.0.1", "::1"} and host in {"127.0.0.1", "localhost", "::1"} and not proxied


def status_payload(db: Session, request: Request) -> dict:
    enabled = is_enabled(db)
    admin = admin_for_request(db, request)
    bypass = bool(admin) or _valid_key(request.query_params.get(BYPASS_QUERY)) \
        or _valid_key(request.headers.get(BYPASS_HEADER)) or _valid_key(request.cookies.get(BYPASS_COOKIE))
    payload: dict = {
        "maintenance": enabled,
        "bypass": bypass,
        "env": env_state() or "auto",
        "local": is_local_request(request),
    }
    if admin is not None:
        payload["admin"] = admin.username
        payload["bypass_key"] = bypass_key()
    return payload
