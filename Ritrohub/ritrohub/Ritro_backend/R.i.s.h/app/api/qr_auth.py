"""QR sign-in (Steam-Guard style) and the Telegram bot glue around it.

Flow
----
1. The desktop/site calls ``POST /api/auth/qr/start`` and gets the public ``token`` (inside
   the QR), a private ``poll_secret`` (kept by the waiting device) and the QR itself.
2. A phone confirms the token either on the site (``POST /api/auth/qr/confirm``, needs a
   signed-in session) or in @Ritro_peak_bot (deep link ``/start qr_<token>``; the bot calls
   the ``/api/auth/qr/bot/*`` routes with ``X-Bot-Token``).
3. The waiting device polls ``GET /api/auth/qr/poll?token=&secret=``; on the first poll
   after confirmation the request is consumed atomically and the response carries the new
   session cookie plus the raw session token (for the launcher).

One-time, short-lived and hashed: the database stores only sha256 digests of the token
and the poll secret, the QR expires after ``qr_login_ttl_seconds`` (120s) and can be
confirmed once.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import set_session, user_payload
from app.api.deps import COOKIE_NAME, current_user
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import digest_token
from app.db.session import get_db
from app.models import LoginQrRequest, SessionToken, TelegramPhoneLink, User
from app.services import otp_flow, telegram_bridge
from app.services.accounts import audit, touch_login, unique_username
from app.services.qr_render import qr_svg

router = APIRouter(prefix="/api/auth", tags=["qr and telegram auth"])
GRACE_SECONDS = 120          # after confirm, the waiting device still has this long to claim


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash(raw: str) -> str:
    return hashlib.sha256(str(raw).encode("utf-8")).hexdigest()


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


class QrStartIn(BaseModel):
    purpose: Literal["site", "launcher"] = "site"
    label: str = Field(default="", max_length=80)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=128)


class CancelIn(TokenIn):
    secret: str = Field(default="", max_length=128)


class BotLinkIn(BaseModel):
    chat_id: str = Field(min_length=1, max_length=32)
    telegram_user_id: str = Field(default="", max_length=32)
    username: str = Field(default="", max_length=64)
    first_name: str = Field(default="", max_length=128)
    phone: str = Field(min_length=5, max_length=24)


class BotChatIn(BaseModel):
    chat_id: str = Field(min_length=1, max_length=32)


class BotTokenIn(TokenIn):
    chat_id: str = Field(min_length=1, max_length=32)


class BotConfirmIn(BotTokenIn):
    phone: str = Field(default="", max_length=24)


def _require_bot(request: Request, db: Session = Depends(get_db)) -> None:
    telegram_bridge.verify_bot_request(request, db)


def _row_by_token(db: Session, token: str) -> LoginQrRequest:
    row = db.query(LoginQrRequest).filter(LoginQrRequest.token_hash == _hash(token)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="این درخواست ورود پیدا نشد یا منقضی شده.")
    return row


def _expire_if_due(db: Session, row: LoginQrRequest, now: datetime) -> str:
    """Effective status; a pending row past its expiry is marked expired once."""
    if row.status == "pending" and _aware(row.expires_at) <= now:
        row.status = "expired"
        db.commit()
    return row.status


def _cookie_user(request: Request, db: Session) -> User | None:
    raw = request.cookies.get(COOKIE_NAME) or ""
    if not raw:
        return None
    session = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(raw)).first()
    if session is None or (session.user_id is None):
        return None
    user = db.get(User, session.user_id)
    return user if user is not None and user.is_active else None


# --- QR sign-in (browser, launcher) ---------------------------------------------------


@router.post("/qr/start")
def qr_start(data: QrStartIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="qr-start", limit=30, window_seconds=3600)
    ttl = max(30, int(settings.qr_login_ttl_seconds))
    now = _now()
    token = secrets.token_urlsafe(32)
    poll_secret = secrets.token_urlsafe(24)
    bot = telegram_bridge.bot_username()
    base = settings.public_base_url.rstrip("/")
    confirm_url = f"{base}/login/qr?t={token}"
    telegram_url = telegram_bridge.telegram_url(f"qr_{token}")
    use_telegram = bool(telegram_bridge.bot_token(db))
    qr_payload = telegram_url if use_telegram else confirm_url
    label = (data.label or "").strip()[:80]
    row = LoginQrRequest(
        token_hash=_hash(token), poll_hash=_hash(poll_secret), purpose=data.purpose,
        status="pending", client_label=label, ip=_ip(request),
        created_at=now, expires_at=now + timedelta(seconds=ttl),
    )
    db.add(row)
    db.commit()
    return {
        "ok": True,
        "token": token,
        "poll_secret": poll_secret,
        "purpose": data.purpose,
        "ttl_seconds": ttl,
        "expires_in": ttl,
        "poll_interval": max(1, int(settings.qr_poll_interval_seconds)),
        "confirm_url": confirm_url,
        "telegram_url": telegram_url if use_telegram else "",
        "bot_username": bot,
        "qr_payload": qr_payload,
        "qr_svg": qr_svg(qr_payload, label=("QR " + ("Ritro" if data.purpose == "site" else "launcher"))),
    }


@router.get("/qr/poll")
def qr_poll(response: Response, request: Request, token: str = Query(min_length=10, max_length=128),
            secret: str = Query(min_length=8, max_length=128), db: Session = Depends(get_db)):
    limiter.check(request, bucket="qr-poll", limit=600, window_seconds=600)
    row = _row_by_token(db, token)
    if not hmac.compare_digest(row.poll_hash, _hash(secret)):
        raise HTTPException(status_code=403, detail="این درخواست ورود معتبر نیست.")
    now = _now()
    status = _expire_if_due(db, row, now)
    expires_in = max(0, int((_aware(row.expires_at) - now).total_seconds()))
    if status == "pending":
        return {"status": "pending", "expires_in": expires_in}
    if status == "confirmed":
        if now > _aware(row.expires_at) + timedelta(seconds=GRACE_SECONDS):
            row.status = "expired"; db.commit()
            return {"status": "expired"}
        claimed = (db.query(LoginQrRequest)
                     .filter(LoginQrRequest.id == row.id, LoginQrRequest.status == "confirmed")
                     .update({"status": "consumed", "consumed_at": now}, synchronize_session=False))
        if claimed != 1:
            db.rollback()
            fresh = db.get(LoginQrRequest, row.id)
            return {"status": (fresh.status if fresh is not None else "consumed")}
        user = db.get(User, row.user_id) if row.user_id else None
        if user is None or not user.is_active:
            db.rollback()
            raise HTTPException(status_code=403, detail="این حساب در دسترس نیست.")
        info = set_session(response, db, user, request)
        touch_login(user)
        audit(db, user.id, "login.qr." + (row.purpose or "site"), request)
        db.commit()
        return {"status": "ok", "user": user_payload(user), "session_token": info.get("token", ""),
                "purpose": row.purpose}
    return {"status": status}


@router.get("/qr/info")
def qr_info(request: Request, token: str = Query(min_length=10, max_length=128), db: Session = Depends(get_db)):
    limiter.check(request, bucket="qr-info", limit=120, window_seconds=600)
    row = _row_by_token(db, token)
    now = _now()
    status = _expire_if_due(db, row, now)
    return {"status": status, "purpose": row.purpose, "label": row.client_label or "",
            "expires_in": max(0, int((_aware(row.expires_at) - now).total_seconds())),
            "bot_username": telegram_bridge.bot_username(),
            "telegram_url": telegram_bridge.telegram_url(f"qr_{token}")}


@router.post("/qr/confirm")
def qr_confirm(data: TokenIn, request: Request, response: Response,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    limiter.check(request, bucket="qr-confirm", limit=30, window_seconds=600)
    row = _row_by_token(db, data.token)
    now = _now()
    status = _expire_if_due(db, row, now)
    if status != "pending":
        detail = ("این QR منقضی شده؛ از دستگاه یک QR تازه بگیر." if status == "expired"
                  else "این QR قبلاً استفاده شده یا لغو شده.")
        raise HTTPException(status_code=409, detail=detail)
    changed = (db.query(LoginQrRequest)
                 .filter(LoginQrRequest.id == row.id, LoginQrRequest.status == "pending",
                         LoginQrRequest.expires_at > now)
                 .update({"status": "confirmed", "user_id": user.id, "origin": "site",
                          "confirmed_at": now}, synchronize_session=False))
    if changed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="این QR همین الان استفاده شد یا منقضی شد؛ یکی تازه بگیر.")
    audit(db, user.id, "qr.confirm", request)
    db.commit()
    return {"ok": True, "username": user.username, "message": "تأیید شد؛ به دستگاه برگرد."}


@router.post("/qr/cancel")
def qr_cancel(data: CancelIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="qr-cancel", limit=60, window_seconds=600)
    row = _row_by_token(db, data.token)
    allowed = bool(data.secret) and hmac.compare_digest(row.poll_hash, _hash(data.secret))
    if not allowed:
        user = _cookie_user(request, db)
        allowed = bool(user is not None and row.user_id is not None and row.user_id == user.id)
    if not allowed:
        raise HTTPException(status_code=403, detail="این درخواست ورود معتبر نیست.")
    if row.status == "pending":
        row.status = "cancelled"
        db.commit()
    return {"ok": True, "status": row.status}


# --- Telegram bot glue (X-Bot-Token) --------------------------------------------------


def _mask(phone: str) -> str:
    return phone[:-7] + "***" + phone[-4:] if len(phone) > 9 else "***"


def _link_phone(db: Session, chat_id: str, phone_raw: str, *, telegram_user_id: str = "",
                username: str = "", first_name: str = "") -> tuple[TelegramPhoneLink, User | None]:
    phone = otp_flow.normalize_or_422(phone_raw)
    now = _now()
    by_phone = db.query(TelegramPhoneLink).filter(TelegramPhoneLink.phone == phone).first()
    by_chat = db.query(TelegramPhoneLink).filter(TelegramPhoneLink.chat_id == chat_id).first()
    if by_phone is not None and by_chat is not None and by_phone.id != by_chat.id:
        db.delete(by_chat); db.flush(); by_chat = None
    row = by_phone or by_chat
    if row is None:
        row = TelegramPhoneLink(phone=phone, chat_id=chat_id, created_at=now)
        db.add(row)
    else:
        row.phone = phone
        row.chat_id = chat_id
    row.telegram_user_id = telegram_user_id[:32]
    row.username = username[:64]
    row.first_name = first_name[:128]
    user = db.query(User).filter(User.phone == phone).first()
    row.user_id = user.id if user is not None else None
    row.updated_at = now
    db.commit()
    return row, user


def _bot_link_for_chat(db: Session, chat_id: str) -> TelegramPhoneLink | None:
    return db.query(TelegramPhoneLink).filter(TelegramPhoneLink.chat_id == chat_id).first()


@router.post("/telegram/link", dependencies=[Depends(_require_bot)])
def telegram_link(data: BotLinkIn, db: Session = Depends(get_db)):
    row, user = _link_phone(db, data.chat_id, data.phone, telegram_user_id=data.telegram_user_id,
                            username=data.username, first_name=data.first_name)
    return {"ok": True, "linked": True, "phone_masked": _mask(row.phone),
            "has_account": user is not None, "username": (user.username if user is not None else ""),
            "bot_username": telegram_bridge.bot_username()}


@router.post("/telegram/status", dependencies=[Depends(_require_bot)])
def telegram_status(data: BotChatIn, db: Session = Depends(get_db)):
    row = _bot_link_for_chat(db, data.chat_id)
    if row is None:
        return {"linked": False, "phone_masked": "", "has_account": False, "username": ""}
    user = db.get(User, row.user_id) if row.user_id else db.query(User).filter(User.phone == row.phone).first()
    return {"linked": True, "phone_masked": _mask(row.phone), "has_account": user is not None,
            "username": (user.username if user is not None else "")}


@router.post("/qr/bot/info", dependencies=[Depends(_require_bot)])
def qr_bot_info(data: BotTokenIn, db: Session = Depends(get_db)):
    row = _row_by_token(db, data.token)
    now = _now()
    status = _expire_if_due(db, row, now)
    link = _bot_link_for_chat(db, data.chat_id)
    user = None
    if link is not None:
        user = db.get(User, link.user_id) if link.user_id else db.query(User).filter(User.phone == link.phone).first()
    return {"status": status, "purpose": row.purpose, "label": row.client_label or "",
            "expires_in": max(0, int((_aware(row.expires_at) - now).total_seconds())),
            "linked": link is not None, "phone_masked": _mask(link.phone) if link is not None else "",
            "has_account": user is not None, "username": (user.username if user is not None else "")}


@router.post("/qr/bot/confirm", dependencies=[Depends(_require_bot)])
def qr_bot_confirm(data: BotConfirmIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="qr-bot", limit=240, window_seconds=600)
    row = _row_by_token(db, data.token)
    now = _now()
    status = _expire_if_due(db, row, now)
    if status != "pending":
        detail = ("این QR منقضی شده؛ از دستگاه یک QR تازه بگیر." if status == "expired"
                  else "این QR قبلاً استفاده شده یا لغو شده.")
        raise HTTPException(status_code=409, detail=detail)
    link = _bot_link_for_chat(db, data.chat_id)
    if data.phone.strip() and data.phone.strip().lower() not in {"none", "-"}:
        link, _ = _link_phone(db, data.chat_id, data.phone)
    if link is None:
        raise HTTPException(status_code=409, detail={"code": "phone_required",
                                                     "message": "برای تأیید ورود، اول شماره موبایل را در ربات بفرست."})
    user = db.query(User).filter(User.phone == link.phone).first()
    created = False
    if user is None:
        user = User(email=None, password_hash=None, username=unique_username(db, "u_" + secrets.token_hex(4)),
                    phone=link.phone, phone_verified=True, role="member")
        user.display_name = user.username
        db.add(user)
        try:
            db.commit(); created = True
        except IntegrityError:
            db.rollback()
            user = db.query(User).filter(User.phone == link.phone).first()
            if user is None:
                raise HTTPException(status_code=409, detail="ساخت حساب ممکن نشد؛ دوباره امتحان کن.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="این حساب در دسترس نیست.")
    user.phone_verified = True
    link.user_id = user.id
    changed = (db.query(LoginQrRequest)
                 .filter(LoginQrRequest.id == row.id, LoginQrRequest.status == "pending",
                         LoginQrRequest.expires_at > now)
                 .update({"status": "confirmed", "user_id": user.id, "origin": "bot",
                          "chat_id": data.chat_id, "confirmed_at": now}, synchronize_session=False))
    if changed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="این QR همین الان استفاده شد یا منقضی شد؛ یکی تازه بگیر.")
    audit(db, user.id, "signup.qr" if created else "login.qr.bot", request)
    db.commit()
    return {"ok": True, "username": user.username, "display_name": user.display_name or user.username,
            "created": created, "message": "ورود تأیید شد؛ به دستگاه برگرد."}


@router.post("/qr/bot/cancel", dependencies=[Depends(_require_bot)])
def qr_bot_cancel(data: BotTokenIn, db: Session = Depends(get_db)):
    row = _row_by_token(db, data.token)
    link = _bot_link_for_chat(db, data.chat_id)
    if row.status == "pending":
        if link is not None or row.chat_id == data.chat_id:
            row.status = "cancelled"
            db.commit()
        else:
            raise HTTPException(status_code=403, detail="این درخواست ورود مال این چت نیست.")
    return {"ok": True, "status": row.status}