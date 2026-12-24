"""Sign in with phone number + 6-digit code (creates the account on first use).

The code goes to the Telegram chat linked to the number when that exists (delivered by the
API server with the bot token), otherwise through the configured SMS provider. A number
not linked to Telegram gets a clear answer with the bot link so it can be linked first.
"""
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.auth import set_session, user_payload
from app.core.rate_limit import limiter
from app.core.config import settings
from app.db.session import get_db
from app.models import User, TelegramPhoneLink
from app.services import otp_flow, telegram_bridge
from app.services.accounts import audit, touch_login, unique_username

router = APIRouter(prefix="/api/auth/phone", tags=["phone"])


class PhoneIn(BaseModel):
    phone: str = Field(min_length=7, max_length=24)


class PhoneVerifyIn(PhoneIn):
    code: str = Field(min_length=4, max_length=8, pattern=r"^[0-9]+$")


def _attach_link(db: Session, phone: str, user: User) -> None:
    link = db.query(TelegramPhoneLink).filter(TelegramPhoneLink.phone == phone).first()
    if link is not None and link.user_id != user.id:
        link.user_id = user.id


@router.post("/request")
def request_code(data: PhoneIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="phone-request", limit=10, window_seconds=3600)
    if not otp_flow.any_login_ready(db):
        raise HTTPException(status_code=503, detail="ورود با شماره موبایل هنوز روی سرور فعال نشده.")
    phone = otp_flow.normalize_or_422(data.phone)
    channel = otp_flow.issue(db, phone, "login")          # same answer whether or not an account exists
    bot = telegram_bridge.bot_username()
    message = ("کد ورود در تلگرام برات اومد." if channel == "telegram"
               else "اگه این شماره معتبر باشه، کد ورود برات پیامک شد.")
    return {"ok": True, "channel": channel, "message": message,
            "ttl_seconds": settings.otp_ttl_seconds, "bot_username": bot,
            "bot_url": telegram_bridge.telegram_url("phone")}


@router.post("/verify")
def verify_code(data: PhoneVerifyIn, response: Response, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="phone-verify", limit=20, window_seconds=900)
    phone = otp_flow.normalize_or_422(data.phone)
    otp_flow.verify(db, phone, "login", data.code)
    user = db.query(User).filter(User.phone == phone).first()
    created = False
    if not user:
        user = User(email=None, password_hash=None, username=unique_username(db, "u_" + secrets.token_hex(4)),
                    phone=phone, phone_verified=True, role="member")
        user.display_name = user.username
        db.add(user)
        try:
            db.commit(); created = True
        except IntegrityError:
            db.rollback()
            user = db.query(User).filter(User.phone == phone).first()
            if not user:
                raise HTTPException(status_code=409, detail="Could not create the account. Try again.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account is unavailable.")
    user.phone_verified = True
    _attach_link(db, phone, user)
    set_session(response, db, user, request); touch_login(user)
    audit(db, user.id, "signup.phone" if created else "login.phone", request)
    db.commit()
    return {"user": user_payload(user)}
