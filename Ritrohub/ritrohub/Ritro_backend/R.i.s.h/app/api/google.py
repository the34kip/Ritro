"""Sign in with Google / connect Google to an existing account (Google Identity Services, ID-token flow).

1. The page asks GET /api/auth/google/config -> {enabled, client_id, nonce}; the nonce is also stored in a signed cookie.
2. Google's button returns a signed ID token (credential) to the page, which POSTs it here.
3. We verify signature, audience, issuer, expiry, the nonce and the Google-verified e-mail (services/google_oidc.py).
No client secret and no redirect URI are involved, so the usual "redirect_uri_mismatch" error cannot happen; the only
Google-side setting is the Authorized JavaScript origin (your https site address).
"""
import hmac
import logging
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.auth import set_session, user_payload
from app.api.deps import current_user
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import SessionToken, User
from app.services import google_oidc as go
from app.services.accounts import audit, sign_in_methods, touch_login, unique_username, provision_allowlisted_admin

log = logging.getLogger("ritro.google")
router = APIRouter(tags=["google"])
NONCE_COOKIE = "ritro_google_nonce"
NONCE_TTL = 900
_signer = lambda: URLSafeTimedSerializer(settings.secret_key, salt="ritro-google-nonce")


def google_ready() -> bool:
    return bool(settings.google_login_enabled and settings.google_client_id.strip())


def _require_enabled():
    if settings.oauth_first_login_required:
        raise HTTPException(status_code=404, detail="First sign-in must use GitHub or Steam.")
    if not google_ready():
        raise HTTPException(status_code=404, detail="Google sign-in is disabled.")


class GoogleIn(BaseModel):
    credential: str = Field(min_length=100, max_length=6000)


def _nonce_from_cookie(request: Request) -> str:
    try:
        return str(_signer().loads(request.cookies.get(NONCE_COOKIE, ""), max_age=NONCE_TTL))
    except BadSignature:
        raise HTTPException(status_code=400, detail="The Google sign-in attempt expired. Reload the page and try again.")


def _verify(request: Request, db: Session, data: GoogleIn, uid=None) -> dict:
    nonce = _nonce_from_cookie(request)
    try:
        return go.verify_id_token(data.credential, settings.google_client_id.strip(), nonce)
    except go.GoogleAuthError as e:
        log.warning("google token rejected: %s", e)
        audit(db, uid, "google.verify_failed", request, str(e)[:200]); db.commit()
        if "download Google keys" in str(e):
            raise HTTPException(status_code=503, detail="Could not reach Google to verify the sign-in. Try again in a minute.")
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified.")


def _avatar(url: str) -> str:
    return url if url.startswith("https://") and len(url) <= 512 else ""


@router.get("/api/auth/google/config")
def google_config(request: Request, response: Response):
    if not google_ready():
        return {"enabled": False}
    limiter.check(request, bucket="google-config", limit=60, window_seconds=300)
    nonce = secrets.token_urlsafe(24)
    response.set_cookie(NONCE_COOKIE, _signer().dumps(nonce), max_age=NONCE_TTL, httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/api")
    return {"enabled": True, "client_id": settings.google_client_id.strip(), "nonce": nonce}


@router.post("/api/auth/google")
def google_sign_in(data: GoogleIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _require_enabled()
    limiter.check(request, bucket="google-login", limit=20, window_seconds=300)
    info = _verify(request, db, data)
    sub, email = info["sub"], info["email"]
    user = db.query(User).filter(User.google_sub == sub).first()
    created = False
    if user is None and email:
        existing = db.query(User).filter(User.email == email).first()
        if existing is not None:
            if not existing.is_active:
                raise HTTPException(status_code=403, detail="This account is unavailable.")
            if existing.google_sub:
                raise HTTPException(status_code=409, detail="This e-mail is already connected to a different Google account.")
            if not existing.email_verified:
                # Someone may have registered this address without owning it. Google proves ownership, so the real
                # owner wins: drop the password the squatter chose and every session opened with it.
                existing.password_hash = None
                db.query(SessionToken).filter(SessionToken.user_id == existing.id).delete(synchronize_session=False)
                existing.email_verified = True
            elif not settings.email_verification_required:
                # The e-mail was never proven on this site, so it cannot be trusted to merge accounts automatically.
                raise HTTPException(status_code=409, detail="This e-mail already has a Ritro account. Sign in with your password, then connect Google from the dashboard.")
            _attach(existing, info)
            audit(db, existing.id, "google.linked", request, "auto, matching verified e-mail")
            user = existing
    if user is None:
        base = (email.split("@")[0] if email else info["name"]) or "google"
        base = "".join(ch for ch in base if ch.isalnum() or ch == "_")[:24] or "google"
        if len(base) < 3: base += "_user"
        user = User(email=email or None, email_verified=bool(email), password_hash=None, role="member",
                    username=unique_username(db, base), display_name=(info["name"] or base)[:20])
        _attach(user, info)
        db.add(user); created = True
    elif not user.is_active:
        raise HTTPException(status_code=403, detail="This account is unavailable.")
    else:
        user.google_avatar_url = _avatar(info["picture"]) or user.google_avatar_url
    # Google identity never grants Owner. Ownership is GitHub numeric-ID bound.
    provision_allowlisted_admin(db, user, request)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()   # a parallel request created the same account first
        user = db.query(User).filter(User.google_sub == sub).first()
        if user is None:
            raise HTTPException(status_code=409, detail="Could not create the account. Try again.")
        created = False
    set_session(response, db, user); touch_login(user)
    audit(db, user.id, "signup.google" if created else "login.google", request)
    db.commit()
    response.delete_cookie(NONCE_COOKIE, path="/api")
    return {"user": user_payload(user), "created": created}


def _attach(user: User, info: dict) -> None:
    user.google_sub = info["sub"]; user.google_email = info["email"]
    user.google_avatar_url = _avatar(info["picture"]); user.google_linked_at = datetime.now(timezone.utc)
    if not user.display_name: user.display_name = info["name"]


@router.post("/api/account/google")
def google_link(data: GoogleIn, request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require_enabled()
    limiter.check(request, bucket="google-link", limit=15, window_seconds=300)
    if user.google_sub:
        raise HTTPException(status_code=409, detail="A Google account is already connected.")
    info = _verify(request, db, data, user.id)
    owner = db.query(User).filter(User.google_sub == info["sub"]).first()
    if owner is not None and owner.id != user.id:
        audit(db, user.id, "google.link_conflict", request); db.commit()
        raise HTTPException(status_code=409, detail="This Google account is connected to another Ritro account.")
    _attach(user, info)
    if not user.email and info["email"] and not db.query(User.id).filter(User.email == info["email"]).first():
        user.email = info["email"]; user.email_verified = True   # Steam/phone-only account gains a verified e-mail
    audit(db, user.id, "google.linked", request)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This Google account is connected to another Ritro account.")
    response.delete_cookie(NONCE_COOKIE, path="/api")
    return {"user": user_payload(user)}


@router.delete("/api/account/google")
def google_unlink(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.google_sub:
        raise HTTPException(status_code=400, detail="No Google account is connected.")
    if len([m for m in sign_in_methods(user) if m != "google"]) < 1:
        raise HTTPException(status_code=400, detail="This is your only way to sign in. Connect another method first.")
    audit(db, user.id, "google.unlinked", request)
    user.google_sub = None; user.google_email = ""; user.google_avatar_url = ""; user.google_linked_at = None
    db.commit()
    return {"user": user_payload(user)}
