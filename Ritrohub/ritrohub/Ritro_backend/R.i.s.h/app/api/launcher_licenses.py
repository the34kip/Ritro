"""Ritro license layer endpoints for the desktop launcher.

The launcher never touches the installed game files. When a signed-in user installs or
opens a game it posts the game to ``POST /api/launcher/licenses/activate`` and writes the
returned ``license_id`` + ``token`` into a tiny ``.ritro-license.json`` next to the exe.
One row per account and game lives in ``launcher_licenses``; only the sha256 digest of
the token is stored, so a re-activation rotates the token on the same license id.

Auth is the launcher session: the ``ritro_session`` cookie or an ``Authorization: Bearer``
token (API token or the site session token handed over by the quick sign-in redirect).
A license is always bound to the authenticated account; no user id is read from the body.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import token_user
from app.db.session import get_db
from app.models import DownloadListing, LauncherLicense, User

router = APIRouter(prefix="/api/launcher/licenses", tags=["launcher-licenses"])

TOKEN_BYTES = 32
PREFIX_LEN = 8
MAX_LISTING_ID = 2_000_000_000


class ActivateIn(BaseModel):
    slug: str = Field(default="", max_length=160)
    title: str = Field(default="", max_length=160)
    steam_appid: int = Field(default=0, ge=0, le=MAX_LISTING_ID)
    listing_id: int = Field(default=0, ge=0, le=MAX_LISTING_ID)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _clean_slug(value: str) -> str:
    return " ".join(str(value or "").strip().lower().split())[:160]


def is_active(row: LauncherLicense, now: datetime | None = None) -> bool:
    """True when the license is neither revoked nor past its optional expiry."""
    now = now or _now()
    if row.revoked_at is not None:
        return False
    expires = _utc(row.expires_at)
    return expires is None or expires > now


def license_payload(row: LauncherLicense, user: User, token: str | None = None) -> dict[str, Any]:
    """The shape the launcher reads: license_id/id, slug, title, steam_appid, account, times."""
    issued = _utc(row.issued_at) or _now()
    expires = _utc(row.expires_at)
    data: dict[str, Any] = {
        "license_id": row.id,
        "id": row.id,
        "slug": row.slug or "",
        "title": row.title or "",
        "steam_appid": int(row.steam_appid or 0),
        "listing_id": int(row.listing_id or 0),
        "account": user.username,
        "username": user.username,
        "issued_at": int(issued.timestamp()),
        "expires_at": int(expires.timestamp()) if expires else None,
        "active": is_active(row),
    }
    if token:
        data["token"] = token
        data["license_token"] = token
    return data


def _find_existing(db: Session, user_id: int, listing_id: int, slug: str, steam_appid: int):
    q = db.query(LauncherLicense).filter(LauncherLicense.user_id == user_id)
    if listing_id:
        row = q.filter(LauncherLicense.listing_id == listing_id).first()
        if row is not None:
            return row
    if slug:
        row = q.filter(LauncherLicense.slug == slug).first()
        if row is not None:
            return row
    if steam_appid:
        row = q.filter(LauncherLicense.steam_appid == steam_appid).first()
        if row is not None:
            return row
    return None


@router.post("/activate")
def activate(
    data: ActivateIn,
    user: User = Depends(token_user),
    db: Session = Depends(get_db),
):
    """Create or refresh the account's license for one game and return its token once."""
    listing: DownloadListing | None = None
    listing_id = int(data.listing_id or 0)
    if listing_id:
        listing = db.get(DownloadListing, listing_id)
        if listing is None:
            listing_id = 0

    slug = _clean_slug(data.slug) or (str(listing.slug or "") if listing is not None else "")
    title = (str(data.title or "").strip())[:160] or (str(listing.title or "") if listing is not None else "")
    steam_appid = int(data.steam_appid or 0) or int((listing.steam_appid if listing is not None else 0) or 0)

    if not listing and slug:
        found = db.query(DownloadListing).filter(DownloadListing.slug == slug).first()
        if found is not None:
            listing = found
            listing_id = listing.id
            title = title or str(listing.title or "")
            steam_appid = steam_appid or int(listing.steam_appid or 0)
    if not slug and not title and not steam_appid and not listing_id:
        raise HTTPException(status_code=400, detail="بازی مشخص نشده؛ اسلاگ یا شناسهٔ لیستینگ را بفرست.")
    if not title and slug:
        title = slug

    row = _find_existing(db, user.id, listing_id, slug, steam_appid)
    now = _now()
    raw = _new_token()
    if row is None:
        row = LauncherLicense(
            user_id=user.id,
            listing_id=listing_id or None,
            slug=slug,
            title=title,
            steam_appid=steam_appid,
            token_hash=_hash_token(raw),
            token_prefix=raw[:PREFIX_LEN],
            issued_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.listing_id = listing_id or row.listing_id
        row.slug = slug or row.slug
        row.title = title or row.title
        row.steam_appid = steam_appid or row.steam_appid
        row.token_hash = _hash_token(raw)
        row.token_prefix = raw[:PREFIX_LEN]
        row.issued_at = now
        row.revoked_at = None
        # An expired license is revived by a fresh activation (no stale past expiry left).
        expires = _utc(row.expires_at)
        if expires is not None and expires <= now:
            row.expires_at = None
        row.updated_at = now
    db.commit()
    db.refresh(row)

    lic = license_payload(row, user, raw)
    # Flat copy at the top level too, so old and new launcher readers both find the fields.
    return {"ok": True, "license": lic, **{k: v for k, v in lic.items() if k not in {"active", "listing_id", "username"}}}


@router.get("/status")
def status(
    listing_id: Annotated[int, Query(ge=0, le=MAX_LISTING_ID)] = 0,
    slug: Annotated[str, Query(max_length=160)] = "",
    steam_appid: Annotated[int, Query(ge=0, le=MAX_LISTING_ID)] = 0,
    license_id: Annotated[int, Query(ge=0, le=MAX_LISTING_ID)] = 0,
    user: User = Depends(token_user),
    db: Session = Depends(get_db),
):
    """Read the signed-in account's license state for one game (or all when no filter)."""
    now = _now()
    q = db.query(LauncherLicense).filter(LauncherLicense.user_id == user.id)

    if license_id:
        row = q.filter(LauncherLicense.id == license_id).first()
        active = bool(row is not None and is_active(row, now))
        return {"licensed": active, "license": license_payload(row, user) if row is not None else None}

    clean = _clean_slug(slug)
    if listing_id or clean or steam_appid:
        rows = q.order_by(LauncherLicense.id.desc()).all()
        match: LauncherLicense | None = None
        for row in rows:
            hit = ((listing_id and row.listing_id == listing_id)
                   or (clean and (row.slug or "").lower() == clean)
                   or (steam_appid and int(row.steam_appid or 0) == steam_appid))
            if not hit:
                continue
            if is_active(row, now):
                match = row
                break
            if match is None:
                match = row
        active = bool(match is not None and is_active(match, now))
        return {"licensed": active, "license": license_payload(match, user) if match is not None else None}

    rows = [r for r in q.order_by(LauncherLicense.id.desc()).all() if is_active(r, now)]
    return {"licensed": bool(rows), "count": len(rows), "licenses": [license_payload(r, user) for r in rows]}
