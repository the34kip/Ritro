"""Signed-in user's own profile, connected identities and security log.

R1-lite: the charm editor (a shop/economy cosmetic) and the public charm profile page
were removed with the commerce layer.
"""
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.auth import COOKIE_NAME, user_payload
from app.api.deps import current_user, require_scope, token_user
from app.api.steam import _profile, apply_profile
from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import DownloadListing, ListingFavourite, User, SessionToken, AuditLog
from app.core.security import digest_token
from app.services import api_tokens, image_mirror, levels, otp_flow, pro as pro_service, profiles, webp_media, xp
from app.services.accounts import audit, sign_in_methods

router = APIRouter(prefix="/api/account", tags=["account"])


class ProfileIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=20)


class PhoneIn(BaseModel):
    phone: str = Field(min_length=7, max_length=24)


class PhoneVerifyIn(PhoneIn):
    code: str = Field(min_length=4, max_length=8, pattern=r"^[0-9]+$")


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    days: int = Field(default=api_tokens.DEFAULT_DAYS, ge=1, le=api_tokens.MAX_DAYS)


class LevelIn(BaseModel):
    """The launcher's level report: xp and level must agree on the shared curve."""
    xp: int = Field(ge=0)
    level: int = Field(ge=1)
    achievements: int = Field(default=0, ge=0)
    games: int = Field(default=0, ge=0)


class LevelVisibilityIn(BaseModel):
    show_level: bool


class AppearanceIn(BaseModel):
    """Release 81: one partial patch of the account's profile look."""
    model_config = ConfigDict(extra="forbid")

    avatar: str | None = Field(default=None, max_length=1024)
    banner: str | None = Field(default=None, max_length=1024)
    background: str | None = Field(default=None, max_length=9)
    accent: str | None = Field(default=None, max_length=9)
    bio: str | None = Field(default=None, max_length=profiles.BIO_MAX)
    pinned: list[int] | None = None


APPEARANCE_IMAGE_BYTES = 1 * 1024 * 1024


def _need_another_method(user: User, removing: str):
    if len([m for m in sign_in_methods(user) if m != removing]) < 1:
        raise HTTPException(status_code=400, detail="This is your only way to sign in. Connect another method first.")


@router.get("/me")
@router.get("/profile")
def profile(request: Request, user: User = Depends(token_user)):
    require_scope(request, "read")
    return {"user": user_payload(user)}


@router.get("/level")
def get_level(request: Request, user: User = Depends(token_user)):
    """The signed-in account's level block (same for every role, cookie or Bearer)."""
    require_scope(request, "read")
    return levels.payload(user)


@router.get("/xp")
def get_xp(request: Request, user: User = Depends(token_user),
           db: Session = Depends(get_db)):
    """Balance, level, next threshold and the latest XP events (last 10 by default)."""
    require_scope(request, "read")
    return xp.summary(db, user)


@router.get("/xp/ping")
@router.post("/xp/ping")
def xp_ping(request: Request, user: User = Depends(token_user),
            db: Session = Depends(get_db)):
    """Daily visit (+1, once per Tehran day); answers with xp_awarded and the fresh block."""
    require_scope(request, "read")
    awarded = xp.award_daily_visit(db, user)
    if awarded:
        db.commit()
    return {"ok": True, "xp_awarded": awarded, **xp.summary(db, user)}


@router.post("/xp/secret-logo")
def xp_secret_logo(request: Request, user: User = Depends(token_user),
                   db: Session = Depends(get_db)):
    """The 0.5% header logo easter egg: +10 levels once per account."""
    require_scope(request, "read")
    result = xp.award_secret_logo(db, user)
    if result.get("awarded"):
        db.commit()
    return {"ok": True, **result, **xp.summary(db, user)}


@router.post("/level")
def update_level(data: LevelIn, request: Request, response: Response,
                 user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Store the launcher's level report, re-checked with the same curve the app uses.

    A level that does not match xp is refused with 400 and the recomputed level in the
    body, and nothing is stored. Otherwise xp and counts only ever go up, the level is
    recomputed from the stored xp, and the row is marked as synced now.
    """
    require_scope(request, "read")
    limiter.check(request, bucket="account-level", limit=30, window_seconds=3600,
                  key=f"user:{user.id}",
                  message="ثبت لول بیش از حد مجاز شد؛ یه ساعت دیگه دوباره امتحان کن.")
    expected = levels.level_for_xp(data.xp)
    if int(data.level) != expected:
        return JSONResponse(status_code=400, content={
            "detail": "لول فرستاده‌شده با امتیاز جور نیست.",
            "level": expected,
        })
    stored_xp = max(int(user.xp or 0), int(data.xp))
    user.xp = stored_xp
    user.level = levels.level_for_xp(stored_xp)
    user.achievements_count = max(int(user.achievements_count or 0), int(data.achievements))
    user.games_count = max(int(user.games_count or 0), int(data.games))
    user.level_updated_at = datetime.now(timezone.utc)
    audit(db, user.id, "account.level_updated", request, f"xp {user.xp} level {user.level}")
    db.commit()
    return levels.payload(user)


@router.patch("/level")
def update_level_visibility(data: LevelVisibilityIn, request: Request,
                            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """«نمایش لول در صفحهٔ عمومی»: any account may hide its level from /member/<public_id>."""
    user.show_level = bool(data.show_level)
    audit(db, user.id, "account.level_visibility", request,
          "show" if user.show_level else "hide")
    db.commit()
    return levels.payload(user)


@router.get("/tokens")
def list_tokens(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The account's launcher tokens (never their plain value; that is shown once)."""
    rows = api_tokens.list_for_user(db, user.id)
    return {"items": [api_tokens.payload(row) for row in rows],
            "default_days": api_tokens.DEFAULT_DAYS,
            "max_days": api_tokens.MAX_DAYS,
            "scopes": list(api_tokens.ALL_SCOPES)}


@router.post("/tokens", status_code=201)
def create_token(data: TokenIn, request: Request, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Make a token for the launcher; the plain value is returned only in this response."""
    limiter.check(request, bucket="api-token-create", limit=10, window_seconds=3600)
    try:
        raw, row = api_tokens.create_token(db, user, data.name, days=data.days)
    except api_tokens.TokenError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit(db, user.id, "account.token_created", request, f"token {row.id} ({row.prefix}…)")
    db.commit()
    return {"token": raw, "item": api_tokens.payload(row),
            "message": "توکن ساخته شد؛ فقط همین یک بار نشون داده می‌شه."}


@router.delete("/tokens/{token_id}")
def revoke_token(token_id: int, request: Request, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    row = api_tokens.revoke(db, user.id, token_id)
    if row is None:
        raise HTTPException(status_code=404, detail="این توکن پیدا نشد.")
    audit(db, user.id, "account.token_revoked", request, f"token {row.id} ({row.prefix}…)")
    db.commit()
    return {"ok": True, "id": row.id}


@router.get("/appearance")
def get_appearance(user: User = Depends(current_user)):
    """This account's own profile look, its Pro state and the colour lists."""
    return {
        "appearance": profiles.public_user_appearance(getattr(user, "profile_appearance", None)),
        "is_pro": pro_service.is_pro(user),
        "options": profiles.palette_options(),
    }


@router.patch("/appearance")
def update_appearance(data: AppearanceIn, request: Request,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Save the profile look: avatar, bio and pinned games for everyone; banner and
    colours only for an active Pro account (refused on the server otherwise)."""
    limiter.check(request, bucket="account-appearance", limit=120, window_seconds=3600,
                  key=f"user:{user.id}")
    is_pro = pro_service.is_pro(user)
    existing = dict(user.profile_appearance) if isinstance(user.profile_appearance, dict) else {}
    merged = dict(existing)
    if not is_pro:
        # A lapsed Pro account keeps its basics editable; the old fancy keys are dropped
        # unless this very request sends one again (which is refused below).
        for key in profiles.PRO_ONLY_FIELDS:
            if key not in data.model_fields_set:
                merged.pop(key, None)
    for key in data.model_fields_set:
        merged[key] = getattr(data, key)
    try:
        clean = profiles.normalize_user_appearance(merged, is_pro=is_pro)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc) or profiles.PRO_ONLY_MESSAGE_FA) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if clean and clean.get("pinned"):
        found = {row[0] for row in (db.query(DownloadListing.id)
                                      .filter(DownloadListing.id.in_(clean["pinned"]),
                                              DownloadListing.status == "approved",
                                              DownloadListing.kind.in_(profiles.PINNED_KINDS))
                                      .all())}
        missing = [value for value in clean["pinned"] if value not in found]
        if missing:
            raise HTTPException(status_code=422,
                                detail="فقط بازی‌های تأییدشدهٔ سایت را می‌توان پین کرد.")
    for key in ("avatar", "banner"):
        if clean and clean.get(key):
            clean[key] = image_mirror.mirror_optional(clean[key]) or clean[key]
    user.profile_appearance = clean or None
    audit(db, user.id, "account.appearance", request,
          f"keys {','.join(sorted(clean.keys()))}" if clean else "cleared")
    db.commit()
    return {
        "ok": True,
        "appearance": profiles.public_user_appearance(user.profile_appearance),
        "is_pro": pro_service.is_pro(user),
        "message": "ظاهر پروفایل ذخیره شد."
        if (not clean or not any(k in clean for k in profiles.PRO_ONLY_FIELDS) or pro_service.is_pro(user))
        else "ذخیره شد.",
    }


@router.post("/appearance/image")
async def upload_appearance_image(request: Request, file: UploadFile = File(...),
                                  kind: str = Form("avatar"), user: User = Depends(current_user),
                                  db: Session = Depends(get_db)):
    """Upload an avatar (everyone) or a banner (Pro only) as WebP under /data/uploads/profiles."""
    limiter.check(request, bucket="account-appearance-image", limit=40, window_seconds=3600,
                  key=f"user:{user.id}")
    kind = str(kind or "avatar").strip().lower()
    if kind not in {"avatar", "banner"}:
        raise HTTPException(status_code=422, detail="نوع تصویر باید avatar یا banner باشد.")
    if kind == "banner" and not pro_service.is_pro(user):
        raise HTTPException(status_code=403, detail=profiles.PRO_ONLY_MESSAGE_FA)
    raw = await file.read(APPEARANCE_IMAGE_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="فایل تصویر خالی است.")
    if len(raw) > APPEARANCE_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="حجم تصویر باید حداکثر ۴ مگابایت باشد.")
    try:
        width, height = webp_media.image_size(raw)
        if width * height > 16_000_000:
            raise HTTPException(status_code=413, detail="ابعاد تصویر بیش از حد بزرگ است.")
        max_side = webp_media.AVATAR_MAX_SIDE if kind == "avatar" else webp_media.BANNER_MAX_SIDE
        converted = webp_media.to_webp(raw, max_side=max_side)
    except webp_media.ImageConvertError:
        raise HTTPException(status_code=415, detail="فایل تصویر معتبر نیست.") from None
    root = Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / profiles.USER_IMAGE_DIR
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.{converted.extension}"
    (root / name).write_bytes(converted.data)
    url = f"/data/uploads/{profiles.USER_IMAGE_DIR}/{name}"
    audit(db, user.id, "account.appearance_image", request, f"{kind} {name}")
    db.commit()
    return {"ok": True, "kind": kind, "image_url": url,
            "width": converted.width, "height": converted.height,
            "bytes": len(converted.data)}


@router.patch("/profile")
def update_profile(data: ProfileIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    name = " ".join(data.display_name.split())
    if not name:
        raise HTTPException(status_code=422, detail="Display name cannot be empty.")
    if len(name) > 20:
        raise HTTPException(status_code=422, detail="Display name must be at most 20 characters.")
    user.display_name = name
    audit(db, user.id, "profile.update", request); db.commit()
    return {"user": user_payload(user)}


@router.post("/steam/refresh")
def steam_refresh(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    limiter.check(request, bucket="steam-refresh", limit=10, window_seconds=300)
    if not user.steam_id:
        raise HTTPException(status_code=400, detail="No Steam account is connected.")
    p = _profile(user.steam_id)
    if not p:
        raise HTTPException(status_code=503, detail="Could not read your Steam profile (is it public, and is STEAM_API_KEY set?).")
    apply_profile(user, p); db.commit()
    return {"user": user_payload(user)}


@router.delete("/steam")
def steam_unlink(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.steam_id:
        raise HTTPException(status_code=400, detail="No Steam account is connected.")
    _need_another_method(user, "steam")
    audit(db, user.id, "steam.unlinked", request, user.steam_id)
    user.steam_id = None; user.steam_persona = ""; user.steam_avatar_url = ""; user.steam_profile_url = ""; user.steam_linked_at = None
    db.commit()
    return {"user": user_payload(user)}


@router.post("/phone/request")
def phone_link_request(data: PhoneIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    limiter.check(request, bucket="phone-link-request", limit=10, window_seconds=3600)
    phone = otp_flow.normalize_or_422(data.phone)
    other = db.query(User.id).filter(User.phone == phone, User.id != user.id).first()
    if other:
        raise HTTPException(status_code=409, detail="This number is already connected to another account.")
    otp_flow.issue(db, phone, "link", user.id)
    return {"ok": True, "message": "A code has been sent.", "ttl_seconds": otp_flow.settings.otp_ttl_seconds}


@router.post("/phone/verify")
def phone_link_verify(data: PhoneVerifyIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    limiter.check(request, bucket="phone-link-verify", limit=20, window_seconds=900)
    phone = otp_flow.normalize_or_422(data.phone)
    otp_flow.verify(db, phone, "link", data.code, user.id)
    user.phone = phone; user.phone_verified = True
    audit(db, user.id, "phone.linked", request)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This number is already connected to another account.")
    return {"user": user_payload(user)}


@router.delete("/phone")
def phone_unlink(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.phone:
        raise HTTPException(status_code=400, detail="No phone number is connected.")
    _need_another_method(user, "phone")
    audit(db, user.id, "phone.unlinked", request)
    user.phone = None; user.phone_verified = False
    db.commit()
    return {"user": user_payload(user)}


@router.get("/devices")
def devices(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The account's active «دستگاه‌های فعال», newest first, with the current one marked."""
    from app.services import sessions as session_service
    keep = digest_token(request.cookies.get(COOKIE_NAME, ""))
    session_service.maybe_prune(db)
    rows = session_service.active_sessions(db, user.id)
    absolute_days = max(1, int(getattr(settings, "session_absolute_days", settings.session_days)))
    return {"items": [session_service.device_payload(row, keep) for row in rows],
            "device_limit": int(settings.session_device_limit),
            "idle_days": int(settings.session_idle_days),
            "absolute_days": absolute_days}


@router.delete("/devices/{session_id}")
def revoke_device(session_id: int, request: Request, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """«خروج از این دستگاه»: one row goes, every other session of the account stays."""
    from app.services import sessions as session_service
    keep = digest_token(request.cookies.get(COOKIE_NAME, ""))
    label = session_service.revoke(db, user.id, session_id, keep)
    if label is None:
        raise HTTPException(status_code=404, detail="این دستگاه پیدا نشد.")
    audit(db, user.id, "sessions.device_revoked", request, f"session {session_id}")
    db.commit()
    return {"ok": True, "revoked_session_id": session_id, "label": label}


@router.post("/logout-all")
def logout_all(request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Sign out every other device; the device making the request keeps its session."""
    from app.services import sessions as session_service
    keep = digest_token(request.cookies.get(COOKIE_NAME, ""))
    n = session_service.revoke_others(db, user.id, keep)
    audit(db, user.id, "sessions.revoked", request, f"{n} sessions"); db.commit()
    return {"ok": True, "revoked": n}


def _publisher_name(listing) -> str:
    """The publisher line under the title: the listing's first company, uppercased."""
    for company in (listing.companies or []):
        name = str((company or {}).get("name") or "").strip() if isinstance(company, dict) else ""
        if name:
            return name.upper()[:80]
    return ""


@router.get("/library")
@router.get("/favourites")
def library(limit: int = 60, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The account's library (کتابخانه / محبوب‌ها): every listing it saved, newest first.

    ``/favourites`` stays as an alias of ``/library`` so an old bookmark or a cached page
    keeps working; both return the same cards. ``saved_at`` is when the listing was added.
    """
    from app.services.downloads import KIND_LABELS_FA
    from app.services import urls as site_urls
    from app.services.sources import resolve, source_map

    limit = max(1, min(int(limit or 60), 200))
    rows = (db.query(ListingFavourite, DownloadListing)
              .join(DownloadListing, DownloadListing.id == ListingFavourite.listing_id)
              .filter(ListingFavourite.user_id == user.id, DownloadListing.status == "approved")
              .order_by(ListingFavourite.created_at.desc()).limit(limit).all())
    registry = source_map(db)
    from app.services import game_links
    games = game_links.game_map(db, [listing for _favourite, listing in rows])
    items = []
    for favourite, listing in rows:
        source = resolve(listing, registry)
        items.append({
            "id": listing.id,
            "slug": listing.slug,
            # The canonical address and the social card, built server-side.
            "url": site_urls.listing_path(listing),
            "share_image": site_urls.share_path(listing.id),
            "title": listing.title,
            "kind": listing.kind,
            "kind_label": KIND_LABELS_FA.get(listing.kind, listing.kind),
            "game_listing_id": int(listing.game_listing_id) if getattr(listing, "game_listing_id", None) else None,
            "related_game": games.get(listing.id),
            "cover": (listing.images or [""])[0] if listing.images else "",
            "summary": listing.summary,
            "source_site_name": source["source_site_name"],
            "source_site_url": source["source_site_url"],
            "source_site_logo": source["source_site_logo"],
            "tags": list(listing.tags or [])[:3],
            "view_count": listing.view_count or 0,
            "download_count": listing.download_count or 0,
            "file_format": listing.file_format or "",
            "file_size_label": listing.file_size_label or "",
            "rating_avg": round(float(listing.rating_avg or 0), 2),
            "rating_count": int(listing.rating_count or 0),
            # Release 102: the 18+ flag for the library card's blurred placeholder.
            "is_adult": bool(getattr(listing, "is_adult", False)),
            # Same header facts the cards draw: publisher caps, the version label and the
            # patch-notes summary (newest entry date and how many there are).
            "publisher": _publisher_name(listing),
            "version": listing.version or "",
            "latest_version": listing.latest_version or listing.version or "",
            "patch_count": int(listing.patch_count or 0),
            "last_update_at": listing.last_update_at.isoformat() if listing.last_update_at else None,
            "saved_at": favourite.created_at.isoformat() if favourite.created_at else None,
        })
    total = (db.query(ListingFavourite)
               .join(DownloadListing, DownloadListing.id == ListingFavourite.listing_id)
               .filter(ListingFavourite.user_id == user.id, DownloadListing.status == "approved").count())
    return {"items": items, "total": int(total)}


@router.get("/security-log")
def security_log(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(AuditLog).filter(AuditLog.user_id == user.id).order_by(AuditLog.id.desc()).limit(20).all()
    return {"items": [{"action": r.action, "ip": r.ip, "at": r.created_at.isoformat()} for r in rows]}
