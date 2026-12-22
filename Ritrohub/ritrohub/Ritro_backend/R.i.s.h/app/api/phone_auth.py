"""Sign in with phone number + SMS code (creates the account on first use)."""
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.auth import set_session, user_payload
from app.core.rate_limit import limiter
from app.core.config import settings
from app.db.session import get_db
from app.models import User
from app.services import otp_flow
from app.services.accounts import audit, touch_login, unique_username

router = APIRouter(prefix="/api/auth/phone", tags=["phone"])


class PhoneIn(BaseModel):
    phone: str = Field(min_length=7, max_length=24)


class PhoneVerifyIn(PhoneIn):
    code: str = Field(min_length=4, max_length=8, pattern=r"^[0-9]+$")


@router.post("/request")
def request_code(data: PhoneIn, request: Request, db: Session = Depends(get_db)):
    if settings.oauth_first_login_required:
        raise HTTPException(status_code=404, detail="First sign-in must use GitHub or Steam.")
    limiter.check(request, bucket="phone-request", limit=10, window_seconds=3600)
    phone = otp_flow.normalize_or_422(data.phone)
    otp_flow.issue(db, phone, "login")          # same answer whether or not an account exists
    return {"ok": True, "message": "If the number is valid, a code has been sent.", "ttl_seconds": otp_flow.settings.otp_ttl_seconds}


@router.post("/verify")
def verify_code(data: PhoneVerifyIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if settings.oauth_first_login_required:
        raise HTTPException(status_code=404, detail="First sign-in must use GitHub or Steam.")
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
    set_session(response, db, user); touch_login(user)
    audit(db, user.id, "signup.phone" if created else "login.phone", request)
    db.commit()
    return {"user": user_payload(user)}
