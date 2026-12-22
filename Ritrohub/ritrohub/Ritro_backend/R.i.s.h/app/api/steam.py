"""Sign in with Steam / connect Steam to an existing account (Steam OpenID 2.0).

R1-lite18: the same guard as GitHub — a per-IP and per-device budget on start and callback,
a one-time flow row (a replayed or foreign nonce fails), failure backoff, and every failure
in the audit log with its reason. Connecting Steam to an account signs the other devices out.
"""
import hmac
import logging
import secrets
import urllib.parse
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.auth import set_session
from app.api.deps import current_user, optional_user
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import User
from app.services import auth_guard
from app.services import steam_openid as so
from app.services.accounts import audit, touch_login, unique_username
from app.services.sessions import request_device_id, revoke_other_devices

log = logging.getLogger("ritro.steam")
router = APIRouter(prefix="/api/auth/steam", tags=["steam"])
FLOW_COOKIE = "ritro_steam_flow"
FLOW_TTL = 600
_signer = lambda: URLSafeTimedSerializer(settings.secret_key, salt="ritro-steam-flow")
START_MESSAGE = "از این دستگاه زیاد تلاش شد؛ چند دقیقه صبر کن و دوباره وارد شو."


def _require_enabled():
    if not settings.steam_login_enabled:
        raise HTTPException(status_code=404, detail="Steam sign-in is disabled.")


def _base() -> str:
    return settings.public_base_url.rstrip("/")


def _start(mode: str, user_id: int = 0):
    nonce = secrets.token_urlsafe(24)
    return nonce, _signer().dumps({"n": nonce, "m": mode, "u": user_id})


def _steam_url(nonce: str) -> str:
    return so.build_login_url(_base(), f"{_base()}/api/auth/steam/callback?s={nonce}")


def _set_flow_cookie(resp, value: str):
    resp.set_cookie(FLOW_COOKIE, value, max_age=FLOW_TTL, httponly=True, secure=settings.cookie_secure, samesite="lax", path="/api/auth/steam")


def _finish(url: str) -> RedirectResponse:
    resp = RedirectResponse(url, status_code=303)
    resp.delete_cookie(FLOW_COOKIE, path="/api/auth/steam")
    return resp


def _auth_redirect(reason: str, retry: int = 0) -> RedirectResponse:
    query = f"/auth?auth_error={urllib.parse.quote(reason)}"
    if retry:
        query += f"&retry_after={int(retry)}"
    return RedirectResponse(query, status_code=303)


def _rate_limited(request: Request, db: Session, bucket: str, limit: int, *, where: str) -> int:
    try:
        limiter.check(request, bucket=bucket, limit=limit, window_seconds=600,
                      message=START_MESSAGE, device=request_device_id(request))
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        retry = 0
        if isinstance(exc.detail, dict):
            retry = int(exc.detail.get("retry_after") or 0)
        auth_guard.log_failure(db, request, "steam", "rate_limited", detail=f"{where} bucket={bucket}")
        return retry or 60
    return 0


@router.get("/login")
def steam_login(request: Request, db: Session = Depends(get_db)):
    _require_enabled()
    wait = auth_guard.blocked_seconds(*auth_guard.keys_for(request))
    if wait:
        auth_guard.log_failure(db, request, "steam", "blocked", detail=f"start blocked for {wait}s")
        return _auth_redirect("blocked", wait)
    retry = _rate_limited(request, db, "steam-start", 30, where="start")
    if retry:
        return _auth_redirect("rate_limited", retry)
    nonce, cookie = _start("login")
    resp = RedirectResponse(_steam_url(nonce), status_code=303)
    _set_flow_cookie(resp, cookie)
    auth_guard.start_flow(db, request, "steam", nonce, mode="login")
    db.commit()
    return resp


@router.post("/link-start")
def steam_link_start(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """POST (not a plain link) so another website cannot start a link flow in the visitor's browser."""
    _require_enabled()
    wait = auth_guard.blocked_seconds(*auth_guard.keys_for(request, user.id))
    if wait:
        auth_guard.log_failure(db, request, "steam", "blocked", user_id=user.id, detail=f"link start blocked for {wait}s")
        raise HTTPException(status_code=429, detail={"message": "چند دقیقه صبر کن و دوباره تلاش کن.", "retry_after": wait})
    retry = _rate_limited(request, db, "steam-start", 30, where="link-start")
    if retry:
        raise HTTPException(status_code=429, detail={"message": START_MESSAGE, "retry_after": retry})
    if user.steam_id:
        raise HTTPException(status_code=409, detail="A Steam account is already connected.")
    nonce, cookie = _start("link", user.id)
    from fastapi.responses import JSONResponse
    resp = JSONResponse({"url": _steam_url(nonce)})
    _set_flow_cookie(resp, cookie)
    auth_guard.start_flow(db, request, "steam", nonce, mode="link", user_id=user.id)
    db.commit()
    return resp


def _profile(steam_id: str) -> dict:
    try:
        return so.fetch_player_summary(steam_id, settings.steam_api_key)
    except so.SteamOpenIDError as e:
        log.warning("steam profile fetch failed: %s", e)
        return {}


def apply_profile(user: User, profile: dict) -> None:
    if profile:
        user.steam_persona = profile.get("persona", "") or user.steam_persona
        user.steam_avatar_url = profile.get("avatar_url", "")
        user.steam_profile_url = profile.get("profile_url", "")


@router.get("/callback")
def steam_callback(request: Request, db: Session = Depends(get_db), me=Depends(optional_user)):
    _require_enabled()
    wait = auth_guard.blocked_seconds(*auth_guard.keys_for(request))
    if wait:
        auth_guard.log_failure(db, request, "steam", "blocked", detail=f"callback blocked for {wait}s")
        return _auth_redirect("blocked", wait)
    retry = _rate_limited(request, db, "steam-callback", 60, where="callback")
    if retry:
        return _auth_redirect("rate_limited", retry)
    try:
        flow = _signer().loads(request.cookies.get(FLOW_COOKIE, ""), max_age=FLOW_TTL)
    except BadSignature:
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "steam", "bad_state", detail="expired flow cookie")
        return _finish("/auth?steam_error=expired")
    if not isinstance(flow, dict) or flow.get("m") not in {"login", "link"} or not isinstance(flow.get("n"), str):
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "steam", "bad_state", detail="malformed flow cookie")
        return _finish("/auth?steam_error=invalid")
    mode = flow.get("m")
    try:
        uid = int(flow.get("u") or 0)
    except (TypeError, ValueError):
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "steam", "bad_state", detail="bad user id in flow")
        return _finish("/auth?steam_error=invalid")
    if uid < 0:
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "steam", "bad_state", detail="negative user id in flow")
        return _finish("/auth?steam_error=invalid")
    fail_to = "/auth" if mode == "link" else "/auth"
    if request.query_params.get("openid.mode") == "cancel":
        auth_guard.log_failure(db, request, "steam", "provider_error", detail="cancelled at Steam")
        return _finish(f"{fail_to}?steam_error=cancelled")
    nonce = request.query_params.get("s", "")
    if not nonce or not hmac.compare_digest(nonce.encode(), str(flow.get("n", "")).encode()):
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "steam", "bad_state", detail="nonce mismatch")
        return _finish(f"{fail_to}?steam_error=invalid")
    if auth_guard.consume_flow(db, request, "steam", nonce, mode=mode) is None:
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "steam", "bad_state", detail="unknown or replayed nonce")
        db.commit()
        return _finish(f"{fail_to}?steam_error=invalid")
    db.commit()
    key = auth_guard.keys_for(request, uid or None)
    try:
        params = so.params_from_pairs(request.query_params.multi_items())
        steam_id = so.verify_callback(params, f"{_base()}/api/auth/steam/callback?s={nonce}")
    except so.SteamOpenIDError as e:
        log.warning("steam verification failed: %s", e)
        auth_guard.note_failure(*key)
        auth_guard.log_failure(db, request, "steam", "provider_error", user_id=uid or None, detail=str(e))
        return _finish(f"{fail_to}?steam_error=invalid")
    profile = _profile(steam_id)
    owner = db.query(User).filter(User.steam_id == steam_id).first()

    if mode == "link":
        if not me or me.id != uid:
            auth_guard.note_failure(*key)
            auth_guard.log_failure(db, request, "steam", "bad_state", user_id=uid or None, detail="link without the starting account")
            return _finish("/auth?steam_error=expired")
        if owner and owner.id != me.id:
            audit(db, me.id, "steam.link_conflict", request, steam_id); db.commit()
            auth_guard.log_failure(db, request, "steam", "provider_error", user_id=me.id, detail="steam already linked elsewhere")
            return _finish("/auth?steam_error=in_use")
        me.steam_id = steam_id; me.steam_linked_at = datetime.now(timezone.utc); apply_profile(me, profile)
        audit(db, me.id, "steam.linked", request, steam_id)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return _finish("/auth?steam_error=in_use")
        # A newly connected sign-in method is a sensitive change: other devices sign in again.
        revoked = revoke_other_devices(db, me.id, request_device_id(request))
        if revoked:
            audit(db, me.id, "sessions.provider_change", request, f"steam linked; {revoked} devices signed out")
            db.commit()
        auth_guard.note_success(*key)
        return _finish("/auth?steam=linked")

    # --- sign in (or first-time sign up) ---
    resp = _finish("/")
    if owner:
        if not owner.is_active:
            auth_guard.log_failure(db, request, "steam", "provider_error", detail="account disabled")
            return _finish("/auth?steam_error=disabled")
        apply_profile(owner, profile)
        touch_login(owner); audit(db, owner.id, "login.steam", request)
        db.commit()
        set_session(resp, db, owner, request); db.commit()
        auth_guard.note_success(*key)
        return resp
    for _ in range(2):
        user = User(email=None, password_hash=None, username=unique_username(db, f"steam_{steam_id[-8:]}"),
                    display_name="", role="member", steam_id=steam_id, steam_linked_at=datetime.now(timezone.utc))
        apply_profile(user, profile)
        user.display_name = (profile.get("persona") or user.username)[:20]
        db.add(user)
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            owner = db.query(User).filter(User.steam_id == steam_id).first()   # parallel callback won the race
            if owner:
                user = owner; break
    else:
        auth_guard.note_failure(*key)
        auth_guard.log_failure(db, request, "steam", "provider_error", detail="could not create account")
        return _finish("/auth?steam_error=failed")
    if not user.is_active:
        auth_guard.log_failure(db, request, "steam", "provider_error", detail="new account disabled")
        return _finish("/auth?steam_error=disabled")
    touch_login(user); audit(db, user.id, "signup.steam", request, steam_id)
    db.commit()
    set_session(resp, db, user, request); db.commit()
    auth_guard.note_success(*key)
    return resp
