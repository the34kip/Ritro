from datetime import datetime, timedelta, timezone
import hashlib, secrets, smtplib
from email.message import EmailMessage
from fastapi import APIRouter, Depends, HTTPException, Request, Response
import logging
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import COOKIE_NAME, current_user
from app.core.config import settings
from app.core.security import hash_password, verify_password, new_session_token, digest_token
from app.db.session import get_db
from app.models import User, SessionToken, EmailActionToken
from app.schemas.schemas import RegisterIn, LoginIn, SetPasswordIn
from app.core.rate_limit import limiter
from app.services.accounts import account_payload, audit, touch_login, provision_allowlisted_admin, reconcile_owner_identity
from app.services import otp_flow as otp_service
from app.services import telegram_bridge
from app.services import xp

log = logging.getLogger("ritro.auth")
DUMMY_HASH = hash_password("ritro-timing-equalizer")
router = APIRouter(prefix="/api/auth", tags=["authentication"])

def user_payload(user: User):
    return account_payload(user)

def set_session(response: Response, db: Session, user: User, request: Request | None = None):
    """One session per device: the row, the device cookie and the calm notice cookie.

    ``app.services.sessions`` owns the absolute/idle/device-cap rules; this wrapper keeps the
    old call shape working for every sign-in route and hands the request in for the label.
    """
    from app.services.sessions import issue_session
    return issue_session(response, db, user, request)

def send_email(to: str, subject: str, body: str):
    if not settings.smtp_host or not settings.smtp_from_email:
        # Never return tokens to the client. Deployment must configure SMTP to deliver links.
        raise HTTPException(status_code=503, detail="Email delivery is not configured. Contact the site administrator.")
    msg = EmailMessage(); msg["Subject"] = subject; msg["From"] = settings.smtp_from_email; msg["To"] = to; msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        server.ehlo()
        if settings.smtp_starttls: server.starttls(); server.ehlo()
        if settings.smtp_username: server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)

def create_action_token(db: Session, user: User, purpose: str) -> str:
    now = datetime.now(timezone.utc)
    db.query(EmailActionToken).filter(EmailActionToken.user_id == user.id, EmailActionToken.purpose == purpose, EmailActionToken.used_at.is_(None)).update({"used_at": now})
    raw = secrets.token_urlsafe(32)
    db.add(EmailActionToken(token_hash=hashlib.sha256(raw.encode()).hexdigest(), user_id=user.id,
        purpose=purpose, expires_at=now + timedelta(minutes=settings.token_expiry_minutes)))
    db.commit()
    return raw

class EmailRequest(BaseModel):
    email: EmailStr
class TokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
class ResetRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=10, max_length=128)

def consume_token(db: Session, raw: str, purpose: str):
    """Atomically consume a one-time action token so concurrent requests cannot replay it."""
    digest = hashlib.sha256(raw.encode()).hexdigest()
    now = datetime.now(timezone.utc)
    row = db.query(EmailActionToken).filter(
        EmailActionToken.token_hash == digest,
        EmailActionToken.purpose == purpose,
        EmailActionToken.used_at.is_(None),
        EmailActionToken.expires_at > now,
    ).first()
    if not row:
        raise HTTPException(status_code=400, detail="This link is invalid or has expired")

    user_id = row.user_id
    claimed = db.query(EmailActionToken).filter(
        EmailActionToken.id == row.id,
        EmailActionToken.used_at.is_(None),
        EmailActionToken.expires_at > now,
    ).update({"used_at": now}, synchronize_session=False)
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="This link is invalid or has expired")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        db.commit()  # A token for a disabled/deleted account remains consumed.
        raise HTTPException(status_code=400, detail="This link is invalid or has expired")
    db.commit()
    return user

@router.post("/register", status_code=201)
def register(data: RegisterIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if settings.oauth_first_login_required:
        raise HTTPException(status_code=403, detail="برای ساخت حساب Ritro ابتدا با GitHub یا Steam وارد شوید.")
    if not settings.password_login_enabled:
        raise HTTPException(status_code=404, detail="Use GitHub or Steam sign-in to create or access a Ritro account.")
    limiter.check(request, bucket="register", limit=5, window_seconds=3600)
    email = str(data.email).lower(); username = data.username.lower()
    if db.query(User).filter((User.email == email) | (User.username == username)).first():
        raise HTTPException(status_code=409, detail="Email or username is already registered")
    user = User(email=email, username=username, display_name=data.display_name.strip(), password_hash=hash_password(data.password))
    user.email_verified = not settings.email_verification_required
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email or username is already registered")
    db.refresh(user)
    if settings.email_verification_required:
        try:
            raw = create_action_token(db, user, "verify")
            link = f"{settings.public_base_url.rstrip('/')}/auth?verify={raw}"
            send_email(user.email, "Verify your Ritro account", f"Verify your Ritro account using this one-time link (expires in {settings.token_expiry_minutes} minutes):\n\n{link}\n\nIf you did not create this account, ignore this email.")
        except HTTPException:
            db.delete(user); db.commit()
            raise
        except Exception:
            log.exception("could not send verification email")
            db.delete(user); db.commit()
            raise HTTPException(status_code=503, detail="Could not send the verification email. Please try again later.")
        return {"ok": True, "message": "Account created. Check your email to verify it before logging in."}
    set_session(response, db, user, request); db.commit()
    return {"user": user_payload(user)}

@router.post("/verify-email")
def verify_email(data: TokenRequest, db: Session = Depends(get_db)):
    user = consume_token(db, data.token, "verify")
    if not user: raise HTTPException(status_code=400, detail="Invalid account")
    user.email_verified = True
    db.commit()
    return {"ok": True, "message": "Email verified. You can now log in."}

@router.post("/resend-verification")
def resend_verification(data: EmailRequest, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="resend-verification", limit=3, window_seconds=3600)
    identifier = data.email.strip().lower()
    user = db.query(User).filter((User.email == identifier) | (User.username == identifier)).first()
    # Same response whether the account exists or not, to reduce account enumeration.
    if user and not user.email_verified:
        try:
            raw = create_action_token(db, user, "verify")
            link = f"{settings.public_base_url.rstrip('/')}/auth?verify={raw}"
            send_email(user.email, "Verify your Ritro account", f"One-time verification link (expires in {settings.token_expiry_minutes} minutes):\n\n{link}")
        except Exception:
            log.exception("could not send verification email")   # same response either way: no account enumeration
    return {"ok": True, "message": "If the account needs verification, an email will be sent."}

@router.post("/forgot-password")
def forgot_password(data: EmailRequest, request: Request, db: Session = Depends(get_db)):
    limiter.check(request, bucket="forgot-password", limit=3, window_seconds=3600)
    user = db.query(User).filter(User.email == str(data.email).lower(), User.is_active.is_(True)).first()
    if user:
        try:
            raw = create_action_token(db, user, "reset")
            link = f"{settings.public_base_url.rstrip('/')}/auth?reset={raw}"
            send_email(user.email, "Reset your Ritro password", f"Use this one-time link to set a new password (expires in {settings.token_expiry_minutes} minutes):\n\n{link}\n\nIf you did not request this, ignore this email.")
        except Exception:
            log.exception("could not send reset email")
    return {"ok": True, "message": "If the email is registered, a password reset link will be sent."}

@router.post("/reset-password")
def reset_password(data: ResetRequest, db: Session = Depends(get_db)):
    user = consume_token(db, data.token, "reset")
    if not user: raise HTTPException(status_code=400, detail="Invalid account")
    if settings.oauth_first_login_required and not (user.github_id or user.steam_id):
        raise HTTPException(status_code=403, detail="Password access requires a verified GitHub or Steam account.")
    user.password_hash = hash_password(data.password)
    db.query(SessionToken).filter(SessionToken.user_id == user.id).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "message": "Password changed. Please log in again on all devices."}

@router.post("/login")
def login(data: LoginIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if not settings.password_login_enabled:
        raise HTTPException(status_code=404, detail="Use GitHub or Steam sign-in to access your Ritro account.")
    limiter.check(request, bucket="login", limit=10, window_seconds=300)
    identifier = data.email.strip().lower()
    user = db.query(User).filter((User.email == identifier) | (User.username == identifier)).first()
    # Steam/phone-only accounts have no password: still run one hash so timing does not reveal that.
    has_password = bool(user and user.password_hash and (not settings.oauth_first_login_required or user.github_id or user.steam_id))
    ok = verify_password(data.password, user.password_hash if has_password else DUMMY_HASH) and has_password
    if not user or not ok or not user.is_active:
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور نادرست است؛ ورود اولیه باید با GitHub یا Steam انجام شود.")
    if settings.email_verification_required and user.email and not user.email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email before logging in")
    # Password authentication never grants Owner. Ownership is GitHub-ID-bound.
    provision_allowlisted_admin(db, user, request)
    set_session(response, db, user, request); touch_login(user); audit(db, user.id, "login.password", request); db.commit()
    return {"user": user_payload(user)}

@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        session = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(token)).first()
        if session: db.delete(session); db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=settings.cookie_secure, samesite="lax")
    return {"ok": True}

@router.get("/options")
def options(db: Session = Depends(get_db)):
    """Expose only methods allowed by the first-login policy and provider configuration.

    Phone login (code in Telegram or SMS) and QR login are verified sign-in methods the
    owner approved separately from the GitHub/Steam-first policy for passwords, so they are
    advertised whenever their delivery is configured.
    """
    first_login = bool(settings.oauth_first_login_required)
    phone_ready = otp_service.any_login_ready(db)
    return {"password": bool(settings.password_login_enabled), "steam": settings.steam_login_enabled,
            "phone": bool(phone_ready),
            "phone_sms": bool(otp_service.sms_ready()),
            "phone_telegram": bool(otp_service.telegram_ready(db)),
            "qr": True,
            "telegram_bot": telegram_bridge.bot_username(),
            "google": bool(settings.google_login_enabled and settings.google_client_id.strip() and not first_login),
            "github": bool(settings.github_login_enabled and settings.github_client_id.strip() and settings.github_client_secret.strip()),
            "oauth_first_login_required": first_login}


@router.post("/set-password")
def set_password(data: SetPasswordIn, request: Request, response: Response, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Set/change a password only after a server-verified GitHub or Steam identity exists."""
    if not settings.password_login_enabled:
        raise HTTPException(status_code=404, detail="Password sign-in is disabled.")
    if settings.oauth_first_login_required and not (user.github_id or user.steam_id):
        raise HTTPException(status_code=403, detail="ابتدا باید حساب GitHub یا Steam را متصل کنید.")
    user.password_hash = hash_password(data.password)
    db.query(SessionToken).filter(SessionToken.user_id == user.id).delete(synchronize_session=False)
    set_session(response, db, user, request)
    audit(db, user.id, "password.set", request)
    db.commit()
    return {"ok": True, "message": "رمز عبور تنظیم شد. برای ورود بعدی می‌توانید از نام کاربری و رمز استفاده کنید."}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Lazy daily visit (+1 XP, once per Tehran day): the site layout calls /me on every page,
    # so a signed-in reader's first visit of the day is rewarded without an extra round-trip.
    try:
        if xp.award_daily_visit(db, user):
            db.commit()
    except Exception:
        db.rollback()
        log.exception("daily xp visit failed")
    return {"user": user_payload(user)}
