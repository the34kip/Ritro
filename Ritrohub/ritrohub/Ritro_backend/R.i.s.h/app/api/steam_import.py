"""Admin API: import a game's details and cover art from Steam (release 68).

Three routes, all behind the same ``publish_listings`` capability the listing editor
asks, all audited like every other panel write:

* ``GET  /api/admin/steam/lookup?appid=...`` — parse a Steam App ID or store link and
  return the fields for the editor to preview and fill (nothing is written);
* ``POST /api/admin/steam/apply`` — take a listing (draft or published) and a Steam App
  ID, fill the listing's empty fields (title only if empty; summary, description, body
  and system requirements if empty or ``force=true``), add the genres as tags, build and
  store the square cover from the game's own Steam art with the Steam logo at the bottom,
  set that cover as the listing's cover and save the App ID on the listing;
* ``POST /api/admin/steam/refresh/{listing_id}`` — pull the cover again for a listing
  that is already linked to a Steam App ID.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import DownloadListing, User
from app.services import companies as company_service
from app.services import editions as edition_service
from app.services import game_links
from app.services import image_mirror
from app.services import steam_import as steam
from app.services.accounts import audit
from app.services.downloads import BODY_MIN, MAX_TAGS
from app.services.roles import has_capability
from app.services.sources import listing_clients, listing_sources, source_map
from app.services.tags import recount_tags, register_tags, tag_slug

router = APIRouter(prefix="/api/admin/steam", tags=["admin steam"])
log = logging.getLogger("ritro.steam_import")

# Steam genres are cleaned by the service's pure helper so the import, crawler and link
# import paths all write the same tag names.
def _genre_tag_name(raw) -> str:
    return steam.genre_tag_name(raw)

MESSAGE_NO_CAPABILITY = "این دسترسی برای حساب تو خاموشه؛ از مالک بخواه از «فضای مالک» روشنش کنه."
MESSAGE_LINKED_ONLY = "این مطلب هنوز به استیم وصل نشده؛ اول شناسه یا لینک استیم رو بزن و «دریافت از استیم»."
MESSAGE_STEAM_NOT_FOUND = "این مطلب پیدا نشد."
MESSAGE_STEAM_SAVED = "اطلاعات استیم ذخیره شد."
MESSAGE_STEAM_COVER = " کاور هم از استیم ساخته شد."
MESSAGE_STEAM_NO_COVER = " ولی کاور عوض نشد: "
MESSAGE_REFRESHED = "کاور از استیم تازه شد."


def _require(actor: User, db: Session) -> None:
    if not has_capability(actor, "publish_listings", db):
        raise HTTPException(status_code=403, detail=MESSAGE_NO_CAPABILITY)


def _http_error(result: dict) -> HTTPException:
    """Map a service failure to the status the panel expects, with its Persian message."""
    code = str(result.get("code") or "")
    status = 422 if code in {"bad_appid", "not_found"} else (502 if code else 422)
    if code == "no_image":
        status = 502
    detail = str(result.get("error") or steam.MESSAGE_NETWORK)
    return HTTPException(status_code=status, detail=detail)


def _listing_payload(db: Session, row: DownloadListing) -> dict:
    """The same payload the editor's edit endpoint returns, so the form can reload it."""
    from app.api import downloads as downloads_api

    registry = source_map(db)
    row_id = row.id
    related_game = game_links.game_for(db, row) if row.kind in game_links.MOD_KINDS else None
    return downloads_api._payload(
        row,
        include_private=True,
        registry=registry,
        sources=listing_sources(db, row_id, registry),
        clients=listing_clients(db, row_id, registry),
        summary=edition_service.summary_for(db, row_id),
        editions=[edition_service.payload(item) for item in edition_service.list_for(db, row_id)],
        related_game=game_links.mini_listing(related_game) if related_game else None,
    )


def _replace_cover(row: DownloadListing, cover_url: str) -> str:
    """Put the fresh cover first and keep the rest of the gallery; returns the old cover."""
    previous = [value for value in (row.images or []) if isinstance(value, str)]
    old_cover = previous[0] if previous else ""
    row.images = [cover_url] + [value for value in previous[1:] if value and value != cover_url]
    return old_cover


def _merge_genre_tags(db: Session, row: DownloadListing, genres: list[str], actor: User) -> bool:
    """Add the Steam genres to the listing's tags as approved registry tags (up to 12)."""
    existing = [str(value) for value in (row.tags or []) if str(value or "").strip()]
    have = {tag_slug(name) for name in existing}
    merged = list(existing)
    for name in genres or []:
        value = _genre_tag_name(name)
        if not value:
            continue
        slug = tag_slug(value)
        if not slug or slug in have:
            continue
        if len(merged) >= MAX_TAGS:
            break
        merged.append(value)
        have.add(slug)
    if merged == existing:
        return False
    public, _pending = register_tags(db, merged, created_by=actor.id, auto_approve=True)
    row.tags = public
    # A tag that was waiting for approval and just came in as a genre is public now.
    public_keys = {tag_slug(name) for name in public}
    row.tags_pending = [name for name in (row.tags_pending or []) if tag_slug(name) not in public_keys]
    return True


def _fill(row: DownloadListing, attr: str, value: str, *, only_if_empty: bool) -> bool:
    """Write one text field when the rules allow it; returns whether it changed."""
    text = str(value or "").strip()
    if not text:
        return False
    current = str(getattr(row, attr, "") or "").strip()
    if only_if_empty and current:
        return False
    if current == text:
        return False
    setattr(row, attr, text)
    return True


def apply_listing(db: Session, row: DownloadListing, raw_appid, *, force: bool = False,
                  actor: User | None = None, request: Request | None = None) -> dict:
    """Fill one listing from Steam and return the report; raises ``HTTPException`` on failure."""
    raw = raw_appid if raw_appid not in (None, "") else (row.steam_appid or "")
    appid = steam.parse_appid(raw)
    if not appid:
        raise HTTPException(status_code=422, detail=steam.MESSAGE_BAD_APPID)
    result = steam.lookup(appid)
    if not result.get("ok"):
        raise _http_error(result)

    previous_tags = list(row.tags or []) + list(row.tags_pending or [])
    changed: list[str] = []
    # Title only when it is empty (an admin may have typed their own spelling already).
    if _fill(row, "title", result.get("name", ""), only_if_empty=True):
        changed.append("title")
    # Summary, description, long body and system requirements: empty, or everything when forced.
    for attr, key in (("summary", "summary"), ("description", "description"),
                      ("body", "body"), ("requirements_min", "requirements_min"),
                      ("requirements_recommended", "requirements_recommended")):
        value = str(result.get(key) or "")
        if attr == "body" and len(value.strip()) < BODY_MIN:
            continue
        if _fill(row, attr, value, only_if_empty=not force):
            changed.append(attr)
    if _merge_genre_tags(db, row, result.get("genres") or [], actor):
        changed.append("tags")
    # Save the Steam developer (appdetails ``developers``) as a company with its Steam CDN
    # logo URL. An existing company's empty logo is filled; a listing that already has a
    # company keeps it.
    company_rows = company_service.ensure_steam_companies(db, result)
    has_company = bool(row.company_id) or any(
        isinstance(item, dict) and str(item.get("name") or "").strip()
        for item in (row.companies or []))
    if company_rows and not has_company:
        company_service.ensure_for_listing(db, row, company_id=company_rows[0].id)
        changed.append("companies")
    row.steam_appid = appid

    cover = steam.download_cover(appid, result)
    old_cover = ""
    if cover.get("ok"):
        old_cover = _replace_cover(row, cover["cover_url"])
        changed.append("images")
    else:
        log.warning("steam cover for listing %s appid %s was not saved: %s",
                    row.id, appid, cover.get("error"))
    row.updated_at = datetime.now(timezone.utc)
    previous_label = f"listing {row.id} steam {appid}"
    audit(db, actor.id if actor else None, "admin.steam_apply", request, previous_label)
    # Release 74: the session runs with autoflush=False, so flush the new tags before the
    # recount reads the listings — otherwise a new genre tag is counted as 0.
    db.flush()
    recount_tags(db, previous_tags + list(row.tags or []) + list(row.tags_pending or []))
    db.commit()
    if old_cover and image_mirror.is_mirror_path(old_cover):
        image_mirror.release_unused(db, [old_cover])
    db.refresh(row)
    message = MESSAGE_STEAM_SAVED + (MESSAGE_STEAM_COVER if cover.get("ok")
                                     else MESSAGE_STEAM_NO_COVER + str(cover.get("error") or ""))
    return {
        "ok": True,
        "appid": appid,
        "changed": changed,
        "cover_ok": bool(cover.get("ok")),
        "cover_url": cover.get("cover_url") if cover.get("ok") else "",
        "cover_source": cover.get("source_url") if cover.get("ok") else "",
        "cover_logo": bool(cover.get("logo")) if cover.get("ok") else False,
        "cover_error": "" if cover.get("ok") else str(cover.get("error") or ""),
        "message": message,
        "listing": _listing_payload(db, row),
    }


@router.get("/lookup")
def steam_lookup(request: Request, appid: str = "", actor: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Parse an App ID or store link and return the Steam fields for the editor preview."""
    _require(actor, db)
    limiter.check(request, bucket="steam-lookup", limit=90, window_seconds=3600)
    result = steam.lookup(appid)
    if not result.get("ok"):
        raise _http_error(result)
    return result


class SteamApplyIn(BaseModel):
    """The editor's «save from Steam»: which listing, which App ID, and whether to overwrite."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    listing_id: int
    appid: str | int | None = None
    force: bool = False


@router.post("/apply")
def steam_apply(data: SteamApplyIn, request: Request, actor: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Fill one listing from Steam: text fields, genre tags, the square cover and the app id."""
    _require(actor, db)
    limiter.check(request, bucket="steam-apply", limit=60, window_seconds=3600)
    row = db.get(DownloadListing, int(data.listing_id))
    if not row:
        raise HTTPException(status_code=404, detail=MESSAGE_STEAM_NOT_FOUND)
    return apply_listing(db, row, data.appid, force=bool(data.force), actor=actor, request=request)


@router.post("/refresh/{listing_id}")
def steam_refresh(listing_id: int, request: Request, actor: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Pull the cover again for a listing already linked to a Steam App ID."""
    _require(actor, db)
    limiter.check(request, bucket="steam-apply", limit=60, window_seconds=3600)
    row = db.get(DownloadListing, int(listing_id))
    if not row:
        raise HTTPException(status_code=404, detail=MESSAGE_STEAM_NOT_FOUND)
    appid = steam.parse_appid(row.steam_appid or "")
    if not appid:
        raise HTTPException(status_code=422, detail=MESSAGE_LINKED_ONLY)
    result = steam.lookup(appid)
    if not result.get("ok"):
        raise _http_error(result)
    cover = steam.download_cover(appid, result)
    if not cover.get("ok"):
        raise _http_error(cover)
    old_cover = _replace_cover(row, cover["cover_url"])
    row.updated_at = datetime.now(timezone.utc)
    audit(db, actor.id, "admin.steam_refresh", request, f"listing {row.id} steam {appid}")
    db.commit()
    if old_cover and image_mirror.is_mirror_path(old_cover):
        image_mirror.release_unused(db, [old_cover])
    db.refresh(row)
    return {
        "ok": True,
        "appid": appid,
        "cover_url": cover["cover_url"],
        "cover_source": cover.get("source_url"),
        "cover_logo": bool(cover.get("logo")),
        "message": MESSAGE_REFRESHED,
        "listing": _listing_payload(db, row),
    }
