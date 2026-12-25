from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models import User, SessionToken
from app.core.security import digest_token
from app.core.config import settings

COOKIE_NAME = "ritro_session"
def current_user(request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="برای این کار باید وارد شوی")
    session = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(token)).first()
    if not session:
        raise HTTPException(status_code=401, detail="نشستت معتبر نیست؛ دوباره وارد شو")
    # Absolute (365 days) and idle (120 days) bounds both live in app/services/sessions.py.
    # A visit on the device restarts the idle clock — at most once an hour, so a busy site
    # does not write a row per request, and someone who is using the site is never signed out.
    from app.services import sessions as session_service
    if not session_service.check_and_touch(db, session):
        db.delete(session); db.commit()
        raise HTTPException(status_code=401, detail="نشست منقضی شده؛ دوباره وارد شو")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="حساب در دسترس نیست")
    session_service.maybe_prune(db)

    absolute_days = max(1, int(getattr(settings, "session_absolute_days", settings.session_days)))
    if db.is_modified(session):
        db.commit()
    response.set_cookie(
        COOKIE_NAME,
        request.cookies[COOKIE_NAME],
        max_age=absolute_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return user

def admin_user(user: User = Depends(current_user)) -> User:
    if user.role not in {"admin", "owner"}:
        raise HTTPException(status_code=403, detail="دسترسی مدیر لازم است")
    return user


from app.services.roles import ADMIN_ROLES, CONTENT_ROLES, OWNER_ROLES

STAFF_ROLES = CONTENT_ROLES          # kept as a name: content routes ask this


def staff_user(user: User = Depends(current_user)) -> User:
    if user.role not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="دسترسی ناظر لازم است")
    return user


def bearer_token(request: Request) -> str | None:
    """The plain token from ``Authorization: Bearer <token>``, or None when no header.

    A header that is present but not a Bearer token is refused instead of silently falling
    back to the cookie, so a misconfigured launcher sees a clear 401.
    """
    header = (request.headers.get("authorization") or "").strip()
    if not header:
        return None
    scheme, _, value = header.partition(" ")
    token = value.strip()
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="هدر ورود درست نیست")
    return token


def _token_identity(request: Request, db: Session) -> User:
    from app.services import api_tokens
    raw = bearer_token(request) or ""
    row = api_tokens.lookup(db, raw)
    if row is not None:
        user = db.get(User, row.user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="حساب در دسترس نیست")
        api_tokens.touch(db, row)
        request.state.auth_method = "token"
        request.state.token_scopes = set(row.scopes or [])
        request.state.api_token_id = row.id
        return user
    # Quick desktop sign-in (ritro://login?token=...): the site's own session token is
    # accepted as a Bearer credential too, with the same absolute/idle/device rules as
    # the cookie path. It carries no API token scopes, exactly like a cookie session.
    session = (db.query(SessionToken).filter(SessionToken.token_hash == digest_token(raw)).first()
               if raw else None)
    if session is not None:
        from app.services import sessions as session_service
        if not session_service.check_and_touch(db, session):
            db.delete(session); db.commit()
            raise HTTPException(status_code=401, detail="نشست منقضی شده؛ دوباره وارد شو")
        user = db.get(User, session.user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="حساب در دسترس نیست")
        if db.is_modified(session):
            db.commit()
        request.state.auth_method = "session"
        request.state.token_scopes = set()
        return user
    raise HTTPException(status_code=401, detail="توکن نامعتبر است یا منقضی شده؛ دوباره وارد شو")


def token_user(request: Request, response: Response, db: Session = Depends(get_db)) -> User:
    """Signed-in user from EITHER the session cookie OR ``Authorization: Bearer``.

    Without an Authorization header this is exactly current_user, cookie and all. Admin
    dependencies keep using current_user, so a token can never open the admin panel.
    """
    if (request.headers.get("authorization") or "").strip():
        return _token_identity(request, db)
    return current_user(request, response, db)


def optional_token_user(request: Request, response: Response, db: Session = Depends(get_db)):
    """Token or cookie if present, else None (for routes guests may also call)."""
    if (request.headers.get("authorization") or "").strip():
        try:
            return _token_identity(request, db)
        except HTTPException:
            return None
    try:
        return current_user(request, response, db)
    except HTTPException:
        return None


def require_scope(request: Request, scope: str) -> None:
    """Refuse a token that lacks this scope; cookie sessions always pass."""
    if getattr(request.state, "auth_method", "") != "token":
        return
    scopes = getattr(request.state, "token_scopes", set())
    if scope not in scopes:
        raise HTTPException(status_code=403, detail="این توکن به این بخش دسترسی نداره.")


def optional_user(request: Request, response: Response, db: Session = Depends(get_db)):
    if (request.headers.get("authorization") or "").strip():
        try:
            return _token_identity(request, db)
        except HTTPException:
            return None
    try:
        return current_user(request, response, db)
    except HTTPException:
        return None


def owner_user(user: User = Depends(current_user)) -> User:
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="دسترسی مالک لازم است")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    """The user panel, roles, sessions, the allowlist and the audit log."""
    if user.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="دسترسی مدیر لازم است")
    return user


def require_capability(capability: str):
    """A FastAPI dependency that asks the one capability helper with this request's DB.

    Turning a capability off for a role or a person makes the matching routes answer 403
    with a Persian message; the owner always passes because has_capability short-circuits
    the owner role.
    """
    def dependency(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
        from app.services.roles import CAPABILITY_DENIED_FA, has_capability
        if not has_capability(user, capability, db):
            raise HTTPException(status_code=403, detail=CAPABILITY_DENIED_FA)
        return user
    return dependency


def field_error(field: str, message: str):
    """A 422 HTTPException whose detail is the Persian message and whose field name
    rides in the X-Ritro-Field header (Latin-1 safe). The panel forms read it to put
    the message under the exact field that failed."""
    from fastapi import HTTPException
    safe = "".join(ch for ch in str(field or "") if 32 <= ord(ch) < 127)[:60]
    return HTTPException(status_code=422, detail=message, headers={"X-Ritro-Field": safe})
