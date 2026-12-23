"""Launcher library link (v1.0.26): installed games are tied to the Ritro account.

When the Ritro Launcher installs a game (site listing or Steam backup) or detects a
game already installed on the machine, it reports it here. The row is kept for good
(Steam-like ownership: anything once added to an account/library stays), so the site
account library, the launcher and the mobile game manager all show the same games,
each tied to its listing id and/or Steam App ID.

Tables are created lazily with ``create_all`` (own metadata) like launcher_social.py,
so this module needs no alembic revision and cannot collide with site migrations.

Routes
* POST /api/launcher/library/sync — register/refresh installed games for the account
* GET  /api/launcher/library      — the account's registered (owned/installed) games
* GET  /api/account/library       — account.library merged with these installed cards
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Session

from app.api.deps import current_user, token_user
from app.db.session import engine, get_db
from app.models import DownloadListing, User

router = APIRouter(prefix="/api/launcher", tags=["launcher-library"])

MAX_SYNC_ITEMS = 500
STEAM_HEADER_URL = "https://shared.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class LibBase(DeclarativeBase):
    pass


class LauncherLibraryItem(LibBase):
    """One game registered by the launcher for an account (permanent once added)."""

    __tablename__ = "launcher_library"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    item_key = Column(String(80), nullable=False)
    listing_id = Column(Integer, default=0, nullable=False)
    steam_appid = Column(Integer, default=0, nullable=False)
    slug = Column(String(160), default="", nullable=False)
    title = Column(String(200), default="", nullable=False)
    kind = Column(String(24), default="game", nullable=False)
    version = Column(String(64), default="", nullable=False)
    # launcher | steam (installed into the Steam library) | system (found on the PC)
    source = Column(String(24), default="launcher", nullable=False)
    first_seen_at = Column(DateTime(timezone=True), default=utcnow)
    last_seen_at = Column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "item_key", name="uq_launcher_library_user_item"),)


_tables_ready = False
_tables_lock = threading.Lock()


def ensure_tables() -> None:
    global _tables_ready
    if _tables_ready:
        return
    with _tables_lock:
        if _tables_ready:
            return
        LibBase.metadata.create_all(bind=engine, checkfirst=True)
        _tables_ready = True


class LibraryItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    listing_id: int = 0
    steam_appid: int = 0
    slug: str = Field(default="", max_length=160)
    title: str = Field(default="", max_length=200)
    kind: str = Field(default="game", max_length=24)
    version: str = Field(default="", max_length=64)
    source: str = Field(default="launcher", max_length=24)


class LibrarySyncIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: list[LibraryItemIn] = Field(default_factory=list, max_length=MAX_SYNC_ITEMS)


def _item_key(item: LibraryItemIn) -> str:
    """Stable key for one installed game: Steam App ID first, then listing id, slug, title."""
    appid = int(item.steam_appid or 0)
    listing_id = int(item.listing_id or 0)
    if appid > 0:
        return f"app:{appid}"
    if listing_id > 0:
        return f"id:{listing_id}"
    slug = (item.slug or "").strip().lower()[:120]
    if slug:
        return f"slug:{slug}"
    title = " ".join((item.title or "").lower().split())[:60]
    return f"title:{title}" if title else ""


def _payload(row: LauncherLibraryItem) -> dict:
    return {
        "id": int(row.id),
        "listing_id": int(row.listing_id or 0),
        "steam_appid": int(row.steam_appid or 0),
        "slug": str(row.slug or ""),
        "title": str(row.title or ""),
        "kind": str(row.kind or "game"),
        "version": str(row.version or ""),
        "source": str(row.source or "launcher"),
        "installed_at": _iso(row.first_seen_at),
        "last_seen_at": _iso(row.last_seen_at),
    }


@router.post("/library/sync")
def library_sync(body: LibrarySyncIn, request: Request, user: User = Depends(token_user),
                 db: Session = Depends(get_db)):
    """Register the launcher's installed games on the signed-in account (additive)."""
    ensure_tables()
    uid = int(user.id)
    now = utcnow()
    existing = {
        row.item_key: row
        for row in db.query(LauncherLibraryItem).filter(LauncherLibraryItem.user_id == uid).all()
    }
    added = 0
    updated = 0
    for item in body.items:
        key = _item_key(item)
        if not key:
            continue
        row = existing.get(key)
        if row is None:
            row = LauncherLibraryItem(user_id=uid, item_key=key, first_seen_at=now, last_seen_at=now)
            db.add(row)
            existing[key] = row
            added += 1
        else:
            row.last_seen_at = now
            updated += 1
        if int(item.listing_id or 0) > 0:
            row.listing_id = int(item.listing_id)
        if int(item.steam_appid or 0) > 0:
            row.steam_appid = int(item.steam_appid)
        if item.slug:
            row.slug = item.slug[:160]
        if item.title:
            row.title = item.title[:200]
        if item.kind:
            row.kind = item.kind[:24]
        if item.version:
            row.version = item.version[:64]
        if item.source:
            row.source = item.source[:24]
    db.commit()
    total = int(db.query(func.count(LauncherLibraryItem.id))
                  .filter(LauncherLibraryItem.user_id == uid).scalar() or 0)
    return {"ok": True, "added": added, "updated": updated, "total": total}


@router.get("/library")
def library_list(user: User = Depends(token_user), db: Session = Depends(get_db)):
    """The account's launcher-registered games, newest first."""
    ensure_tables()
    rows = (db.query(LauncherLibraryItem)
              .filter(LauncherLibraryItem.user_id == int(user.id))
              .order_by(LauncherLibraryItem.first_seen_at.desc(), LauncherLibraryItem.id.desc())
              .limit(MAX_SYNC_ITEMS).all())
    return {"items": [_payload(row) for row in rows], "total": len(rows)}


def _find_listing(db: Session, row: LauncherLibraryItem) -> Optional[DownloadListing]:
    listing = None
    if int(row.listing_id or 0) > 0:
        listing = db.get(DownloadListing, int(row.listing_id))
        if listing is not None and listing.status != "approved":
            listing = None
    if listing is None and int(row.steam_appid or 0) > 0:
        listing = (db.query(DownloadListing)
                     .filter(DownloadListing.steam_appid == int(row.steam_appid),
                             DownloadListing.status == "approved")
                     .order_by(DownloadListing.id.asc()).first())
    if listing is None and row.slug:
        listing = (db.query(DownloadListing)
                     .filter(DownloadListing.slug == row.slug,
                             DownloadListing.status == "approved").first())
    return listing


def installed_library_cards(db: Session, user_id: int, limit: int = 200) -> tuple[list[dict], int]:
    """Cards for the account library page: one per registered installed game."""
    ensure_tables()
    rows = (db.query(LauncherLibraryItem)
              .filter(LauncherLibraryItem.user_id == int(user_id))
              .order_by(LauncherLibraryItem.first_seen_at.desc(), LauncherLibraryItem.id.desc())
              .limit(int(limit or 200)).all())
    from app.services.downloads import KIND_LABELS_FA
    from app.services import urls as site_urls

    out: list[dict] = []
    for row in rows:
        listing = _find_listing(db, row)
        kind = str((listing.kind if listing is not None else row.kind) or "game")
        if listing is not None:
            cover = (listing.images or [""])[0] if listing.images else ""
            item = {
                "id": int(listing.id),
                "slug": listing.slug,
                "url": site_urls.listing_path(listing),
                "title": listing.title,
                "kind": listing.kind,
                "kind_label": KIND_LABELS_FA.get(listing.kind, listing.kind),
                "cover": cover,
                "summary": listing.summary or "",
                "tags": list(listing.tags or [])[:3],
                "view_count": int(listing.view_count or 0),
                "download_count": int(listing.download_count or 0),
                "file_format": listing.file_format or "",
                "file_size_label": listing.file_size_label or "",
                "rating_avg": round(float(listing.rating_avg or 0), 2),
                "rating_count": int(listing.rating_count or 0),
                "is_adult": bool(getattr(listing, "is_adult", False)),
                "publisher": "",
                "version": listing.version or "",
                "latest_version": listing.latest_version or listing.version or "",
                "patch_count": int(listing.patch_count or 0),
                "last_update_at": _iso(listing.last_update_at),
                "saved_at": _iso(row.first_seen_at),
                "source_site_name": listing.source_site_name or "",
                "source_site_url": listing.source_site_url or "",
                "source_site_logo": listing.source_site_logo or "",
            }
        else:
            appid = int(row.steam_appid or 0)
            item = {
                "id": int(row.listing_id or 0),
                "slug": row.slug or (f"steam-{appid}" if appid else f"launcher-{row.id}"),
                "url": "",
                "title": row.title or (f"Steam App {appid}" if appid else "بازی نصب‌شده"),
                "kind": kind,
                "kind_label": KIND_LABELS_FA.get(kind, kind),
                "cover": STEAM_HEADER_URL.format(appid=appid) if appid > 0 else "",
                "summary": "نصب‌شده با لانچر ریترو",
                "tags": [],
                "view_count": 0,
                "download_count": 0,
                "file_format": "",
                "file_size_label": "",
                "rating_avg": 0.0,
                "rating_count": 0,
                "is_adult": False,
                "publisher": "",
                "version": row.version or "",
                "latest_version": row.version or "",
                "patch_count": 0,
                "last_update_at": None,
                "saved_at": _iso(row.first_seen_at),
                "source_site_name": "",
                "source_site_url": "",
                "source_site_logo": "",
            }
        item["installed"] = True
        item["installed_source"] = str(row.source or "launcher")
        item["installed_at"] = _iso(row.first_seen_at)
        item["steam_appid"] = int(row.steam_appid or 0)
        out.append(item)
    total = int(db.query(func.count(LauncherLibraryItem.id))
                  .filter(LauncherLibraryItem.user_id == int(user_id)).scalar() or 0)
    return out, total


# --- account library merge -----------------------------------------------------------

# Registered BEFORE app.api.account.router in main.py so GET /api/account/library (and its
# /favourites alias) answers with the favourites of account.py PLUS the installed games.
account_router = APIRouter(prefix="/api/account", tags=["account-library"])


@account_router.get("/library")
@account_router.get("/favourites")
def account_library_with_installed(limit: int = 60, user: User = Depends(current_user),
                                   db: Session = Depends(get_db)):
    """Account library = saved listings (account.py) + launcher-installed games."""
    from app.api import account as account_api
    data = account_api.library(limit=limit, user=user, db=db)
    items = list(data.get("items") or [])
    total = int(data.get("total") or len(items))
    try:
        installed, _ = installed_library_cards(db, int(user.id), limit)
        seen_ids = {int(it.get("id") or 0) for it in items if it.get("id")}
        seen_slugs = {str(it.get("slug") or "") for it in items}
        fresh = [it for it in installed
                 if (not it.get("id") or int(it.get("id") or 0) not in seen_ids)
                 and str(it.get("slug") or "") not in seen_slugs]
        if fresh:
            items.extend(fresh)
            total += len(fresh)
    except Exception:
        pass
    return {"items": items, "total": total}
