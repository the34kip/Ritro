"""Per-device sessions with real time bounds (R1-lite18).

One row in ``sessions`` is one signed-in device. The rules, all configurable and all read
from the server clock only:

* **absolute** — ``SESSION_ABSOLUTE_DAYS`` (default 365): a session expires then, full stop;
* **idle** — ``SESSION_IDLE_DAYS`` (default 120): a device unused that long signs itself out.
  Any authenticated request moves ``last_seen_at`` (at most once an hour, so a busy site
  does not write on every call), and that is what keeps the device alive — a visitor who is
  using the site is never signed out;
* **device cap** — ``SESSION_DEVICE_LIMIT`` (default 10): the 11th sign-in revokes the oldest
  device and the visitor is told so in one calm line.

The device cookie (``ritro_device``) is an opaque random id; the label is derived from the
User-Agent for the account page only («کروم روی ویندوز», «اپلیکیشن تلگرام»).
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import digest_token
from app.models import SessionToken

DEVICE_COOKIE = "ritro_device"
NOTICE_COOKIE = "ritro_device_notice"
TOUCH_SECONDS = 3600


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def new_device_id() -> str:
    return secrets.token_hex(20)


def device_label(user_agent: str | None) -> str:
    """A short Persian label for a device, from its User-Agent only (never trusted)."""
    ua = (user_agent or "").lower()
    if not ua:
        return "دستگاه ناشناس"
    if "telegram" in ua:
        return "اپلیکیشن تلگرام"
    if "instagram" in ua:
        return "اینستاگرام"
    if "fbav" in ua or "fb_iab" in ua:
        return "اپلیکیشن فیسبوک"
    if "edg/" in ua or "edgios" in ua:
        browser = "اج"
    elif "opr/" in ua or "opera" in ua:
        browser = "اپرا"
    elif "samsungbrowser" in ua:
        browser = "سامسونگ اینترنت"
    elif "firefox" in ua or "fxios" in ua:
        browser = "فایرفاکس"
    elif "chrome" in ua or "crios" in ua:
        browser = "کروم"
    elif "safari" in ua:
        browser = "سافاری"
    else:
        browser = "مرورگر"
    if "android" in ua:
        system = "اندروید"
    elif "iphone" in ua or "ipad" in ua or "ipod" in ua:
        system = "آی‌او‌اس"
    elif "windows" in ua:
        system = "ویندوز"
    elif "mac os x" in ua or "macintosh" in ua:
        system = "مک"
    elif "linux" in ua:
        system = "لینوکس"
    else:
        system = ""
    return f"{browser} روی {system}" if system else browser


def request_device_id(request: Request | None) -> str:
    if request is None:
        return ""
    return (request.cookies.get(DEVICE_COOKIE) or "").strip()[:64]


def _alive(query, now: datetime):
    """Only sessions that are neither past their absolute cap nor idle-expired."""
    idle_days = max(1, int(settings.session_idle_days))
    idle_cutoff = now - timedelta(days=idle_days)
    return query.filter(
        SessionToken.expires_at > now,
        (SessionToken.last_seen_at.is_(None) & (SessionToken.created_at > idle_cutoff))
        | (SessionToken.last_seen_at > idle_cutoff),
    )


def active_sessions(db: Session, user_id: int) -> list[SessionToken]:
    return (_alive(db.query(SessionToken), _now())
            .filter(SessionToken.user_id == user_id)
            .order_by(SessionToken.created_at.desc()).all())


def issue_session(response, db: Session, user, request: Request | None = None) -> dict:
    """Create the session row and set both cookies; returns the device facts for the page.

    The same browser signing in again replaces its own row (one device, one session), and a
    sign-in beyond the device cap takes the oldest device out first.
    """
    now = _now()
    device_id = request_device_id(request) or new_device_id()
    label = device_label(request.headers.get("user-agent") if request is not None else "")
    revoked_label = None

    if device_id:
        db.query(SessionToken).filter(SessionToken.user_id == user.id,
                                      SessionToken.device_id == device_id).delete(synchronize_session=False)

    cap = max(1, int(settings.session_device_limit))
    rows = active_sessions(db, user.id)
    while len(rows) >= cap:
        oldest = rows.pop()   # newest first, so the tail is the oldest
        revoked_label = oldest.device_label or "دستگاه قدیمی"
        db.delete(oldest)
        db.flush()

    token = secrets.token_urlsafe(32)
    absolute_days = max(1, int(getattr(settings, "session_absolute_days", settings.session_days)))
    db.add(SessionToken(token_hash=digest_token(token), user_id=user.id,
                        expires_at=now + timedelta(days=absolute_days),
                        created_at=now, last_seen_at=now,
                        device_id=device_id, device_label=label))
    response.set_cookie("ritro_session", token, max_age=absolute_days * 86400,
                        httponly=True, secure=settings.cookie_secure, samesite="lax", path="/")
    response.set_cookie(DEVICE_COOKIE, device_id, max_age=absolute_days * 86400,
                        httponly=True, secure=settings.cookie_secure, samesite="lax", path="/")
    if revoked_label:
        # Read by /account only to say one calm line; it is not a session or a secret.
        response.set_cookie(NOTICE_COOKIE, quote(revoked_label), max_age=180,
                            httponly=False, secure=settings.cookie_secure, samesite="lax", path="/")
    return {"device_id": device_id, "device_label": label, "revoked_label": revoked_label, "token": token}


def check_and_touch(db: Session, session: SessionToken) -> bool:
    """False when this session is over (absolute or idle expiry); else refresh it if due."""
    now = _now()
    expires = _as_utc(session.expires_at)
    if expires is None or expires <= now:
        return False
    last = _as_utc(session.last_seen_at) or _as_utc(session.created_at) or now
    if last + timedelta(days=max(1, int(settings.session_idle_days))) <= now:
        return False
    if session.last_seen_at is None or now - last > timedelta(seconds=TOUCH_SECONDS):
        session.last_seen_at = now
    return True


def device_payload(session: SessionToken, current_hash: str) -> dict:
    last = _as_utc(session.last_seen_at) or _as_utc(session.created_at)
    idle_ends = (last or _now()) + timedelta(days=max(1, int(settings.session_idle_days)))
    absolute = _as_utc(session.expires_at)
    return {
        "id": session.id,
        "label": session.device_label or "دستگاه بدون نام",
        "created_at": _as_utc(session.created_at).isoformat() if session.created_at else None,
        "last_seen_at": last.isoformat() if last else None,
        "idle_ends_at": idle_ends.isoformat(),
        "expires_at": absolute.isoformat() if absolute else None,
        "current": session.token_hash == current_hash,
    }


def revoke(db: Session, user_id: int, session_id: int, current_hash: str) -> str | None:
    """Delete one device's session; returns its label, or None when it was not the user's."""
    row = db.query(SessionToken).filter(SessionToken.id == session_id,
                                        SessionToken.user_id == user_id).first()
    if row is None:
        return None
    label = row.device_label or "دستگاه"
    db.delete(row)
    return label


def revoke_other_devices(db: Session, user_id: int, keep_device_id: str) -> int:
    """Sign every other device out, keeping the one that just made a sensitive change."""
    query = db.query(SessionToken).filter(SessionToken.user_id == user_id)
    if keep_device_id:
        query = query.filter(SessionToken.device_id != keep_device_id)
    return query.delete(synchronize_session=False)


def revoke_others(db: Session, user_id: int, keep_hash: str) -> int:
    return (db.query(SessionToken)
              .filter(SessionToken.user_id == user_id, SessionToken.token_hash != keep_hash)
              .delete(synchronize_session=False))


_prune_tick = {"n": 0}


def maybe_prune(db: Session) -> int:
    """Prune now and then rather than on every request (a cron-free cleanup)."""
    _prune_tick["n"] = (_prune_tick["n"] + 1) % 200
    if _prune_tick["n"]:
        return 0
    removed = prune(db)
    if removed:
        db.commit()
    return removed


def prune(db: Session) -> int:
    """Drop sessions past their absolute cap or past the idle window; called on read."""
    now = _now()
    idle_cutoff = now - timedelta(days=max(1, int(settings.session_idle_days)))
    stale = (SessionToken.expires_at <= now) | (
        (SessionToken.last_seen_at.is_(None) & (SessionToken.created_at <= idle_cutoff))
        | (SessionToken.last_seen_at <= idle_cutoff))
    return db.query(SessionToken).filter(stale).delete(synchronize_session=False)
