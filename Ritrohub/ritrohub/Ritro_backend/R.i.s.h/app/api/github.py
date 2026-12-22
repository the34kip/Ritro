"""GitHub OAuth sign-in. The provider identity is verified server-side; tokens never reach the browser.

R1-lite18 adds the sign-in guard: the start and the callback each have their own per-IP and
per-device budget, the ``state`` is a one-time row in ``auth_flows`` (replayed or foreign
states fail), repeated failures back off and every failure is written to the audit log with
its reason (``bad_state``, ``provider_error``, ``blocked``, ``rate_limited``).
"""
import json
import logging
import secrets
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.auth import set_session
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import User
from app.services import auth_guard
from app.services.accounts import audit, touch_login, unique_username, provision_allowlisted_admin, reconcile_owner_identity, is_configured_owner_github_id
from app.services.sessions import request_device_id, revoke_other_devices

log = logging.getLogger("ritro.github")
router = APIRouter(prefix="/api/auth/github", tags=["github"])
COOKIE = "ritro_github_flow"
TTL = 600
signer = lambda: URLSafeTimedSerializer(settings.secret_key, salt="ritro-github-oauth")

START_MESSAGE = "از این دستگاه زیاد تلاش شد؛ چند دقیقه صبر کن و دوباره وارد شو."


def _enabled():
    if not settings.github_login_enabled or not settings.github_client_id or not settings.github_client_secret:
        raise HTTPException(status_code=404, detail="GitHub sign-in is not configured.")


def _base():
    return settings.public_base_url.rstrip("/")


def _request_json(url: str, *, data: bytes | None = None, headers: dict | None = None) -> dict | list:
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "RitroHub", "Accept": "application/json", **(headers or {})}, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            raw = response.read(1024 * 1024)
        return json.loads(raw.decode("utf-8"))
    except Exception as exc:
        log.warning("GitHub OAuth provider request failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="ارتباط امن با GitHub برقرار نشد؛ دوباره تلاش کن.")


def _auth_redirect(reason: str, retry: int = 0) -> RedirectResponse:
    query = f"/auth?auth_error={urllib.parse.quote(reason)}"
    if retry:
        query += f"&retry_after={int(retry)}"
    return RedirectResponse(query, status_code=303)


def _rate_limited(request: Request, db: Session, bucket: str, limit: int, *, where: str) -> int:
    """Apply the budget and return the wait when it is hit (0 when the request may go on)."""
    try:
        limiter.check(request, bucket=bucket, limit=limit, window_seconds=600,
                      message=START_MESSAGE, device=request_device_id(request))
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        retry = 0
        if isinstance(exc.detail, dict):
            retry = int(exc.detail.get("retry_after") or 0)
        auth_guard.log_failure(db, request, "github", "rate_limited", detail=f"{where} bucket={bucket}")
        return retry or 60
    return 0


@router.get("/login")
def login(request: Request, db: Session = Depends(get_db)):
    _enabled()
    wait = auth_guard.blocked_seconds(*auth_guard.keys_for(request))
    if wait:
        auth_guard.log_failure(db, request, "github", "blocked", detail=f"start blocked for {wait}s")
        return _auth_redirect("blocked", wait)
    retry = _rate_limited(request, db, "github-start", 30, where="start")
    if retry:
        return _auth_redirect("rate_limited", retry)
    state = secrets.token_urlsafe(32)
    callback = f"{_base()}/api/auth/github/callback"
    query = urllib.parse.urlencode({"client_id": settings.github_client_id, "redirect_uri": callback, "scope": "read:user user:email", "state": state})
    response = RedirectResponse("https://github.com/login/oauth/authorize?" + query, status_code=303)
    response.set_cookie(COOKIE, signer().dumps({"state": state}), max_age=TTL, httponly=True, secure=settings.cookie_secure, samesite="lax", path="/api/auth/github")
    auth_guard.start_flow(db, request, "github", state)
    db.commit()
    return response


def _finish(path: str):
    response = RedirectResponse(path, status_code=303)
    response.delete_cookie(COOKIE, path="/api/auth/github")
    return response


@router.get("/callback")
def callback(request: Request, db: Session = Depends(get_db)):
    _enabled()
    wait = auth_guard.blocked_seconds(*auth_guard.keys_for(request))
    if wait:
        auth_guard.log_failure(db, request, "github", "blocked", detail=f"callback blocked for {wait}s")
        return _auth_redirect("blocked", wait)
    retry = _rate_limited(request, db, "github-callback", 60, where="callback")
    if retry:
        return _auth_redirect("rate_limited", retry)
    try:
        flow = signer().loads(request.cookies.get(COOKIE, ""), max_age=TTL)
        state_cookie = flow.get("state") if isinstance(flow, dict) else flow
    except BadSignature:
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "github", "bad_state", detail="expired flow cookie")
        return _finish("/auth?github_error=expired")
    state = request.query_params.get("state", "")
    if not isinstance(state_cookie, str) or not state or not secrets.compare_digest(state, state_cookie):
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "github", "bad_state", detail="state mismatch")
        return _finish("/auth?github_error=state")
    # The signed cookie only binds the browser; the server's own row decides. A replayed or
    # never-started state finds no row (or a used one) and is refused — and consumed.
    if auth_guard.consume_flow(db, request, "github", state) is None:
        auth_guard.note_failure(*auth_guard.keys_for(request))
        auth_guard.log_failure(db, request, "github", "bad_state", detail="unknown or replayed state")
        db.commit()
        return _finish("/auth?github_error=state")
    db.commit()
    key = auth_guard.keys_for(request)
    code = request.query_params.get("code", "")
    if not code or request.query_params.get("error"):
        auth_guard.log_failure(db, request, "github", "provider_error", detail="cancelled or no code")
        return _finish("/auth?github_error=cancelled")
    callback_url = f"{_base()}/api/auth/github/callback"
    token_data = urllib.parse.urlencode({"client_id": settings.github_client_id, "client_secret": settings.github_client_secret, "code": code, "redirect_uri": callback_url}).encode()
    token = _request_json("https://github.com/login/oauth/access_token", data=token_data)
    access_token = token.get("access_token") if isinstance(token, dict) else None
    if not access_token:
        auth_guard.note_failure(*key)
        auth_guard.log_failure(db, request, "github", "provider_error", detail="no access token")
        return _finish("/auth?github_error=token")
    headers = {"Authorization": f"Bearer {access_token}"}
    profile = _request_json("https://api.github.com/user", headers=headers)
    if not isinstance(profile, dict) or not profile.get("id"):
        auth_guard.note_failure(*key)
        auth_guard.log_failure(db, request, "github", "provider_error", detail="empty profile")
        return _finish("/auth?github_error=profile")
    emails = _request_json("https://api.github.com/user/emails", headers=headers)
    verified_email = next((str(item.get("email", "")).strip().lower() for item in emails if item.get("verified") and item.get("primary") and item.get("email")), "") if isinstance(emails, list) else ""
    github_id = str(profile["id"])
    user = db.query(User).filter(User.github_id == github_id).first()
    if user is None and verified_email:
        existing = db.query(User).filter(User.email == verified_email).first()
        if existing:
            if not existing.is_active:
                auth_guard.log_failure(db, request, "github", "provider_error", detail="disabled by email")
                return _finish("/auth?github_error=disabled")
            if existing.email_verified:
                user = existing
            else:
                # Never merge a GitHub identity into an unverified local email account.
                auth_guard.log_failure(db, request, "github", "provider_error", detail="unverified email collision")
                return _finish("/auth?github_error=account_exists")
    first_link = bool(user is not None and not user.github_id)
    if user is None:
        handle = str(profile.get("login") or f"github_{github_id}")[:24]
        username = unique_username(db, handle)
        user = User(email=verified_email or None, email_verified=bool(verified_email), password_hash=None,
                    username=username, display_name=str(profile.get("name") or handle)[:20], role="member")
        db.add(user)
    elif not user.is_active:
        auth_guard.log_failure(db, request, "github", "provider_error", detail="account disabled")
        return _finish("/auth?github_error=disabled")
    user.github_id = github_id
    user.github_username = str(profile.get("login") or "")[:20]
    avatar = str(profile.get("avatar_url") or "")
    avatar_host = urllib.parse.urlparse(avatar).hostname or ""
    user.github_avatar_url = avatar if avatar.startswith("https://") and (avatar_host == "githubusercontent.com" or avatar_host.endswith(".githubusercontent.com")) else ""
    user.github_profile_url = f"https://github.com/{urllib.parse.quote(user.github_username)}" if user.github_username else ""
    user.github_linked_at = datetime.now(timezone.utc)
    if not user.display_name:
        user.display_name = str(profile.get("name") or user.github_username)[:20]
    # Never trust the browser-provided login name/email for ownership.
    # Ownership is granted only from GitHub's server-verified numeric user ID.
    owner_match = is_configured_owner_github_id(github_id)
    if owner_match:
        user.role = "owner"
    elif user.role == "owner":
        # A legacy/manual owner role cannot survive a non-owner GitHub login.
        user.role = "member"
        audit(db, user.id, "security.owner_demoted", request, f"github_id={github_id}")
    else:
        provision_allowlisted_admin(db, user, request)
    try:
        db.flush()
        if owner_match:
            reconcile_owner_identity(db, request=request, preferred_user=user)
        audit(db, user.id, "login.github", request, f"github_id={github_id}")
        touch_login(user)
        db.commit()
        response = _finish("/")
        session = set_session(response, db, user, request)
        if first_link:
            # A newly connected sign-in method is a sensitive change: the other devices must
            # sign in again. The device doing it keeps its own fresh session.
            revoked = revoke_other_devices(db, user.id, session.get("device_id", ""))
            if revoked:
                audit(db, user.id, "sessions.provider_change", request, f"github linked; {revoked} devices signed out")
        db.commit()
        auth_guard.note_success(*key)
        return response
    except IntegrityError:
        db.rollback()
        auth_guard.note_failure(*key)
        auth_guard.log_failure(db, request, "github", "provider_error", detail="identity conflict")
        return _finish("/auth?github_error=conflict")
