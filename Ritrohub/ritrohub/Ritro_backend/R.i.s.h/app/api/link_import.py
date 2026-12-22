"""Admin API: add a game by pasting a link (release 78).

``POST /api/admin/games/import-link`` reads one public page (Steam through the existing
Steam import service, any other site through ``app.services.link_import``), mirrors the
cover to this server as WebP and creates a draft game listing with title, description,
image, tags and the link as the game's source. An Iranian download page's link is also
stored as an external download part and its site joins the source registry. No game file
is ever uploaded. Admin and owner only, audited, rate-limited.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.api import downloads as downloads_api
from app.core.rate_limit import limiter
from app.db.session import SessionLocal, get_db
from app.models import DownloadListing, SourceSite, User
from app.services import companies
from app.services import gallery_media
from app.services import image_mirror
from app.services import link_import
from app.services import par30_steam_map
from app.services import steam_import
from app.services.accounts import audit
from app.services.downloads import DownloadValidationError, validate_listing_payload
from app.services.sources import KIND_SOURCE
from app.services.tags import tag_slug

router = APIRouter(prefix="/api/admin/games", tags=["admin games"])

MESSAGE_DENIED = "افزودن بازی با لینک فقط برای مدیر و مالک بازه."
MESSAGE_CREATED = "پیش‌نویس بازی از روی لینک ساخته شد."
BODY_FALLBACK = "توضیحی برای این بازی از روی لینک خوانده نشد؛ متنش را در پنل کامل کن."


class ImportLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    url: str = Field(min_length=4, max_length=1024)
    kind: Literal["game", "featured"] = "game"



def _mirror_local(url: str) -> str:
    text = str(url or "").strip()
    if not text:
        return ""
    if text.startswith("/data/") or text.startswith("/assets/"):
        return text
    if not image_mirror.is_remote_url(text):
        return ""
    local = image_mirror.mirror_url(text)
    return local if local.startswith(image_mirror.MIRROR_URL_PREFIX) else ""


def _steam_gallery(appid: int, data: dict | None = None, cover_url: str = "",
                   banner_url: str = "", logo_url: str = "") -> dict:
    """Images + tagged gallery media (orientation, external trailers) for one App ID.

    Release 108: goes through ``gallery_media.build_gallery`` so poster / header / logo
    become WebP on the download server when remote storage is on, screenshots stay
    external links tagged by orientation and trailers are external video links.
    """
    lookup: dict = dict(data or {})
    if banner_url and not lookup.get("header_image"):
        lookup["header_image"] = banner_url
    if logo_url and not lookup.get("logo_url"):
        lookup["logo_url"] = logo_url
    if not lookup and appid:
        lookup = {"logo_url": steam_import.logo_url(int(appid))}
    try:
        built = gallery_media.build_gallery(int(appid), lookup, cover_url=cover_url)
    except Exception:
        built = {"images": [], "gallery_media": []}
    images = list(built.get("images") or [])
    media = list(built.get("gallery_media") or [])
    if not images and cover_url:
        images = [cover_url]
    # Release 106 compatibility: RIT_MIRROR_IMAGES=1 still mirrors the gallery locally.
    if image_mirror.mirror_all_enabled():
        mirrored = [_mirror_local(url) or url for url in images]
        images = [url for url in dict.fromkeys(mirrored) if url][:6]
    return {"images": images, "gallery_media": media}


def _steam_images(appid: int, data: dict | None = None, cover_url: str = "",
                  banner_url: str = "", logo_url: str = "") -> list[str]:
    """Cover (square, logo at bottom), Steam banner, Steam game logo and screenshots."""
    return _steam_gallery(appid, data, cover_url, banner_url, logo_url)["images"]


def _merge_steam_tags(tags: list, lookup: dict | None) -> list[str]:
    """The listing's existing tags plus the Steam genres as site tags (up to 12)."""
    merged = [str(name).strip() for name in (tags or []) if str(name or "").strip()]
    seen = {tag_slug(name) for name in merged}
    for name in steam_import.genre_tag_names((lookup or {}).get("genres") or [])[:12]:
        slug = tag_slug(name)
        if not slug or slug in seen:
            continue
        if len(merged) >= 12:
            break
        merged.append(name)
        seen.add(slug)
    return merged


def _steam_company_payload(entries: list[dict]) -> list[dict]:
    return [{"name": item["name"], "logo": item.get("logo") or ""} for item in entries]


def _steam_art_for_title(title: str, url: str = "") -> dict | None:
    """Steam App ID + artwork + gallery for a game name or source post; None if unmatched.

    Release 108: the Par30Games -> Steam map is checked first (by post URL, then title)
    and the title search is only the fallback.
    """
    appid = 0
    matched_name = ""
    try:
        mapped = par30_steam_map.appid_for(url=url, title=title)
        appid = int(mapped or 0)
    except Exception:
        appid = 0
    if not appid:
        try:
            match = steam_import.match_title(title)
        except Exception:
            match = {}
        try:
            appid = int(match.get("appid") or 0)
        except (TypeError, ValueError):
            appid = 0
        matched_name = str(match.get("name") or "")
    if not appid:
        return None
    result = steam_import.lookup(appid)
    if not result.get("ok"):
        return None
    cover = steam_import.download_cover(appid, result)
    cover_url = str(cover.get("cover_url") or "") if cover.get("ok") else ""
    gallery = _steam_gallery(appid, result, cover_url=cover_url)
    if not gallery["images"]:
        return None
    return {"appid": appid, "images": gallery["images"],
            "gallery_media": gallery["gallery_media"],
            "matched_name": str(result.get("name") or matched_name or ""),
            "lookup": result}


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _ensure_source_site(db: Session, name: str, url: str) -> SourceSite:
    clean_name = " ".join(str(name or "").split())[:120] or (urlsplit(url).hostname or "منبع")
    if len(clean_name) < 2:
        clean_name = (urlsplit(url).hostname or "منبع")[:120]
    row = (db.query(SourceSite)
             .filter(func.lower(SourceSite.name) == clean_name.lower(),
                     SourceSite.kind == KIND_SOURCE).first())
    if row is not None:
        return row
    next_order = (db.query(func.max(SourceSite.sort_order)).scalar() or 0) + 1
    row = SourceSite(name=clean_name, url=_origin(url)[:1024], logo="", kind=KIND_SOURCE,
                     platform="", sort_order=next_order, is_active=True)
    db.add(row)
    db.flush()
    return row


def _mirror_cover(raw_url: str) -> tuple[str, bool]:
    """Mirror the page's cover into our storage as WebP; returns (path, ok)."""
    url = str(raw_url or "").strip()
    if not url:
        return "", False
    if url.startswith("/data/") or url.startswith("/assets/"):
        return url, True
    if not image_mirror.is_remote_url(url):
        return "", False
    local = image_mirror.mirror_url(url)
    if local.startswith(image_mirror.MIRROR_URL_PREFIX):
        return local, True
    return "", False


@router.post("/import-link", status_code=201)
def import_game_by_link(data: ImportLinkIn, request: Request,
                        actor: User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    """Read one link, create a draft game listing and report the fields that were unread."""
    limiter.check(request, bucket="game-link-import", limit=20, window_seconds=3600)
    try:
        result = link_import.read_link(data.url)
    except link_import.LinkImportError as exc:
        status = 422 if exc.code in {"bad_url", "bad_host"} else (
            404 if exc.code == "not_found" else 502)
        raise HTTPException(status_code=status, detail=exc.message) from None
    except Exception:
        raise HTTPException(status_code=502,
                            detail="خواندن این لینک انجام نشد؛ یه بار دیگه امتحان کن.") from None

    unread = list(result.get("unread") or [])
    found = []
    for key, label in (("title", "عنوان"), ("summary", "خلاصه"), ("body", "توضیحات"),
                       ("image_url", "کاور"), ("tags", "ژانرها و برچسب‌ها")):
        if result.get(key):
            found.append(label)

    url = result.get("source_url") or result["url"]
    host = urlsplit(url).hostname or ""
    title = str(result.get("title") or "").strip() or f"بازی از {host}"
    title = link_import.clip(title, 120)
    if len(title) < 3:
        title = (title + " بازی")[:120]
    summary = link_import.clip(result.get("summary") or "", 240)
    description = link_import.clip(result.get("description") or summary or "", 600)
    body = str(result.get("body") or "").strip() or description
    if len(body) < 20:
        body = (body + "\n\n" + BODY_FALLBACK).strip()
    body = link_import.clip(body, 20000)

    images: list[str] = []
    gallery_entries: list[dict] = []
    steam_appid: int | None = None
    matched_steam_name = ""
    steam_lookup: dict | None = None
    raw_cover = str(result.get("image_url") or "")
    if result.get("source") == "steam":
        # Steam genres and the developer come from this same lookup, even when no cover
        # could be built, so the listing still gets its tags and company.
        steam_lookup = {
            "genres": result.get("genres") or [],
            "developers": result.get("developers") or [],
            "publishers": result.get("publishers") or [],
            "logo_url": result.get("logo_url") or "",
            "header_image": result.get("header_image") or result.get("banner_url") or "",
            "screenshots": result.get("screenshots") or [],
            "trailers": result.get("trailers") or [],
        }
        if result.get("image_local") and raw_cover:
            try:
                steam_appid = int(result.get("appid") or 0) or None
            except (TypeError, ValueError):
                steam_appid = None
            if steam_appid:
                built = _steam_gallery(steam_appid, steam_lookup, cover_url=raw_cover,
                                       banner_url=str(result.get("banner_url") or ""),
                                       logo_url=str(result.get("logo_url") or ""))
                images = built["images"]
                gallery_entries = built["gallery_media"]
            if not images:
                images = [raw_cover]
    else:
        # Release 78: crawled games take their poster, banner and logo from Steam when a
        # match is found; the source site's og:image is only the fallback.
        art = _steam_art_for_title(title, url=url)
        if art and art.get("images"):
            images = art["images"]
            gallery_entries = list(art.get("gallery_media") or [])
            steam_appid = int(art["appid"])
            matched_steam_name = str(art.get("matched_name") or "")
            steam_lookup = art.get("lookup") or None
            unread = [item for item in unread if item != "کاور"]
        elif raw_cover:
            local_cover, ok = _mirror_cover(raw_cover)
            if ok:
                images = [local_cover]
            else:
                unread.append("کاور (ذخیره روی سرور انجام نشد)")

    tags = _merge_steam_tags(list(result.get("tags") or []), steam_lookup)
    company_entries = (companies.steam_company_entries(steam_lookup, fetch=companies.fetch_logo_bytes)
                       if steam_lookup else [])
    site_name = str(result.get("site_name") or "").strip() or host
    iranian = bool(result.get("iranian"))
    sources: list[SourceSite] = []
    parts: list[dict] = []
    source_site_url = url
    if iranian:
        parts = []
        for group in result.get("download_groups") or []:
            version = str((group or {}).get("version") or "").strip()
            for index, url in enumerate((group or {}).get("urls") or [], 1):
                label = f"{site_name}: دانلود"
                if version:
                    label += f" {version}"
                if len((group or {}).get("urls") or []) > 1:
                    label += f" ({index})"
                parts.append({"label": label[:120], "url": url})
        if not parts:
            parts = [{"label": "دانلود", "url": url}]
        try:
            source_row = _ensure_source_site(db, site_name, url)
            sources = [source_row]
            source_site_url = source_row.url or _origin(url)
        except Exception:
            db.rollback()
            unread.append("ثبت سایت منبع")
    raw = {
        "title": title,
        "kind": data.kind,
        "summary": summary,
        "description": description,
        "body": body,
        "source_site_name": site_name[:120],
        "source_site_url": source_site_url,
        "source_site_logo": "",
        "images": images,
        "gallery_media": gallery_entries,
        "requirements_min": str(result.get("requirements_min") or "")[:2000],
        "requirements_recommended": str(result.get("requirements_recommended") or "")[:2000],
        "companies": _steam_company_payload(company_entries),
        "download_parts": parts,
        "archive_password": str(result.get("archive_password") or "")[:120],
        "tags": tags,
        "contributor_name": (actor.display_name or actor.username)[:80],
        "file_size_label": "",
        "file_format": "",
        "version": str(result.get("version") or "")[:40],
        "video_url": "",
    }
    try:
        clean = validate_listing_payload(raw, require_parts=False)
    except DownloadValidationError as exc:
        raise HTTPException(status_code=422,
                            detail=f"ساخت پیش‌نویس از این لینک ممکن نشد: {exc.message}") from None
    if steam_appid:
        clean["steam_appid"] = int(steam_appid)
    company_rows = companies.ensure_steam_companies(db, entries=company_entries) if company_entries else []
    row = downloads_api._create_listing(db, request, actor, clean, status="pending",
                                        sources=sources,
                                        company_id=company_rows[0].id if company_rows else None)
    audit(db, actor.id, "admin.game_link_import", request,
          f"listing {row.id} from {host} unread={len(unread)}")
    db.commit()
    db.refresh(row)
    registry = downloads_api.source_map(db)
    payload = downloads_api._payload(
        row, include_private=True, registry=registry,
        sources=downloads_api.listing_sources(db, row.id, registry),
        clients=downloads_api.listing_clients(db, row.id, registry),
        summary=downloads_api.edition_service.summary_for(db, row.id),
    )
    unread_text = (" این بخش‌ها خوانده نشد: " + "، ".join(unread)) if unread else ""
    return {
        "ok": True,
        "listing": payload,
        "source": result.get("source") or "generic",
        "steam_appid": steam_appid,
        "steam_matched_name": matched_steam_name,
        "found": found,
        "unread": unread,
        "iranian_download": iranian,
        "message": MESSAGE_CREATED + unread_text,
    }


# --- GameQ bulk crawler (release 78) ------------------------------------------------

_GAMEQ_LOCK = threading.Lock()
_GAMEQ_RUNS: dict[str, dict] = {}
_GAMEQ_ACTIVE = {"run_id": ""}
_GAMEQ_KEEP = 10


class GameqCrawlIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_per_run: int = Field(default=100, ge=1, le=500)
    delay_seconds: float = Field(default=1.0, ge=0.0, le=10.0)
    max_pages: int = Field(default=60, ge=1, le=200)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _gameq_public(run: dict) -> dict:
    return {
        "run_id": run.get("run_id", ""),
        "status": run.get("status", "running"),
        "started_at": run.get("started_at", ""),
        "finished_at": run.get("finished_at", ""),
        "max_per_run": run.get("max_per_run", 100),
        "delay_seconds": run.get("delay_seconds", 1.0),
        "pages_fetched": run.get("pages_fetched", 0),
        "posts_seen": run.get("posts_seen", 0),
        "created": run.get("created", 0),
        "skipped": run.get("skipped", 0),
        "failed": run.get("failed", 0),
        "current": run.get("current", ""),
        "items": list(run.get("items", [])),
        "errors": list(run.get("errors", [])),
        "error": run.get("error", ""),
    }


def _gameq_exists(db: Session, url: str) -> bool:
    variants = {url, url.rstrip("/"), url.rstrip("/") + "/"}
    return (db.query(DownloadListing.id)
              .filter(DownloadListing.source_site_url.in_(list(variants))).first() is not None)


def _gameq_post_slug(url: str) -> str:
    parts = [part for part in urlsplit(url).path.split("/") if part]
    return (parts[-1] if parts else "game").replace("-", " ")[:120]


def _create_gameq_listing(db: Session, actor: User, source_row: SourceSite,
                          url: str, kind: str, raw: bytes, content_type: str) -> DownloadListing:
    fields = link_import.read_gameq_post(raw, content_type, url)
    title = link_import.clip(fields.get("title") or _gameq_post_slug(url), 120)
    if len(title) < 3:
        title = (title + " بازی")[:120]
    summary = link_import.clip(fields.get("summary") or "", 240)
    description = link_import.clip(fields.get("description") or summary or "", 600)
    body = str(fields.get("body") or "").strip() or description
    if len(body) < 20:
        body = (body + "\n\n" + BODY_FALLBACK).strip()
    body = link_import.clip(body, 20000)
    images: list[str] = []
    gallery_entries: list[dict] = []
    steam_appid: int | None = None
    steam_lookup: dict | None = None
    art = _steam_art_for_title(title, url=url)
    if art and art.get("images"):
        images = art["images"]
        gallery_entries = list(art.get("gallery_media") or [])
        steam_appid = int(art["appid"])
        steam_lookup = art.get("lookup") or None
    else:
        local_cover, cover_ok = _mirror_cover(fields.get("image") or "")
        if cover_ok:
            images = [local_cover]
    tags = _merge_steam_tags(list(fields.get("tags") or []), steam_lookup)
    company_entries = (companies.steam_company_entries(steam_lookup, fetch=companies.fetch_logo_bytes)
                       if steam_lookup else [])
    clean = validate_listing_payload({
        "title": title,
        "kind": kind,
        "summary": summary,
        "description": description,
        "body": body,
        "source_site_name": link_import.GAMEQ_SOURCE_NAME,
        "source_site_url": url,
        "source_site_logo": "",
        "images": images,
        "gallery_media": gallery_entries,
        "requirements_min": "",
        "requirements_recommended": "",
        "companies": _steam_company_payload(company_entries),
        "download_parts": [{"label": "دانلود از GameQ", "url": url}],
        "archive_password": "",
        "tags": tags,
        "contributor_name": (actor.display_name or actor.username)[:80],
        "file_size_label": "",
        "file_format": "",
        "version": "",
        "video_url": "",
    }, require_parts=False)
    if steam_appid:
        clean["steam_appid"] = int(steam_appid)
    company_rows = companies.ensure_steam_companies(db, entries=company_entries) if company_entries else []
    return downloads_api._create_listing(db, None, actor, clean, status="pending",
                                         sources=[source_row],
                                         company_id=company_rows[0].id if company_rows else None)


def _gameq_worker(run_id: str, actor_id: int, max_per_run: int,
                  delay_seconds: float, max_pages: int) -> None:
    def update(**changes):
        with _GAMEQ_LOCK:
            run = _GAMEQ_RUNS.get(run_id)
            if run is not None:
                run.update(changes)

    db = SessionLocal()
    try:
        actor = db.get(User, actor_id)
        if actor is None:
            update(status="failed", error="حساب شروع کننده پیدا نشد.", finished_at=_now_iso())
            return
        source_row = _ensure_source_site(db, link_import.GAMEQ_SOURCE_NAME, link_import.GAMEQ_BASE)
        db.commit()
        created = skipped = failed = pages = seen_count = 0
        items: list[dict] = []
        errors: list[str] = []
        stop = False
        for category_url, kind in link_import.GAMEQ_CATEGORIES:
            if stop:
                break
            page_url = category_url
            pages_for_category = 0
            while page_url and pages_for_category < max_pages and not stop:
                update(current=page_url)
                try:
                    raw, content_type, final_url = link_import.fetch_page(page_url)
                except link_import.LinkImportError as exc:
                    errors.append(f"{page_url}: {exc.message}")
                    break
                except Exception as exc:
                    errors.append(f"{page_url}: {type(exc).__name__}")
                    break
                pages += 1
                pages_for_category += 1
                listing_page = link_import.gameq_list_page(raw, content_type, final_url or page_url)
                posts = listing_page.get("posts") or []
                update(pages_fetched=pages)
                for post in posts:
                    if created >= max_per_run:
                        stop = True
                        break
                    post_url = post["url"]
                    seen_count += 1
                    update(posts_seen=seen_count, current=post_url)
                    if _gameq_exists(db, post_url):
                        skipped += 1
                        update(skipped=skipped)
                        continue
                    try:
                        post_raw, post_type, post_final = link_import.fetch_page(post_url)
                        row = _create_gameq_listing(db, actor, source_row, post_url, kind,
                                                    post_raw, post_type)
                        created += 1
                        item = {"id": row.id, "title": row.title, "url": post_url,
                                "kind": kind, "slug": row.slug}
                        items.append(item)
                        update(created=created, items=items[-200:])
                    except link_import.LinkImportError as exc:
                        failed += 1
                        errors.append(f"{post_url}: {exc.message}")
                        update(failed=failed)
                    except Exception as exc:
                        failed += 1
                        errors.append(f"{post_url}: {type(exc).__name__}")
                        update(failed=failed)
                    update(errors=errors[-10:])
                    if delay_seconds > 0:
                        time.sleep(delay_seconds)
                if created >= max_per_run:
                    stop = True
                    break
                next_url = listing_page.get("next") or ""
                if not next_url or next_url == page_url:
                    break
                page_url = next_url
                if delay_seconds > 0:
                    time.sleep(delay_seconds)
        status = "done"
        summary = (f"run {run_id}: created {created}, skipped {skipped}, "
                   f"failed {failed}, pages {pages}")
        audit(db, actor_id, "admin.gameq_crawl_done", None, summary)
        db.commit()
        update(status=status, finished_at=_now_iso(), current="", created=created,
               skipped=skipped, failed=failed, pages_fetched=pages, posts_seen=seen_count,
               items=items[-200:], errors=errors[-10:])
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        update(status="failed", error=f"{type(exc).__name__}: {exc}", finished_at=_now_iso())
    finally:
        try:
            db.close()
        except Exception:
            pass
        with _GAMEQ_LOCK:
            if _GAMEQ_ACTIVE.get("run_id") == run_id:
                _GAMEQ_ACTIVE["run_id"] = ""


@router.post("/gameq/crawl", status_code=202)
def start_gameq_crawl(data: GameqCrawlIn, request: Request,
                       actor: User = Depends(admin_user),
                       db: Session = Depends(get_db)):
    """Start a background GameQ crawl: drafts appear in the review queue for approval."""
    limiter.check(request, bucket="gameq-crawl-start", limit=10, window_seconds=3600)
    with _GAMEQ_LOCK:
        active_id = _GAMEQ_ACTIVE.get("run_id", "")
        active = _GAMEQ_RUNS.get(active_id) if active_id else None
        if active is not None and active.get("status") == "running":
            raise HTTPException(status_code=409,
                                detail="یک خزش GameQ همین حالا در حال اجراست؛ صبر کن تموم شه.")
        run_id = uuid4().hex[:10]
        run = {
            "run_id": run_id, "status": "running", "started_at": _now_iso(),
            "finished_at": "", "max_per_run": int(data.max_per_run),
            "delay_seconds": float(data.delay_seconds), "pages_fetched": 0,
            "posts_seen": 0, "created": 0, "skipped": 0, "failed": 0,
            "current": "", "items": [], "errors": [], "error": "",
        }
        _GAMEQ_RUNS[run_id] = run
        _GAMEQ_ACTIVE["run_id"] = run_id
        # Keep the state map small: drop the oldest finished runs beyond the last 10.
        if len(_GAMEQ_RUNS) > _GAMEQ_KEEP:
            for old_id in list(_GAMEQ_RUNS.keys())[:-_GAMEQ_KEEP]:
                if old_id != run_id:
                    _GAMEQ_RUNS.pop(old_id, None)
        public = _gameq_public(run)
    audit(db, actor.id, "admin.gameq_crawl_start", request,
          f"run {run_id} max {data.max_per_run} delay {data.delay_seconds}")
    db.commit()
    thread = threading.Thread(
        target=_gameq_worker,
        args=(run_id, actor.id, int(data.max_per_run), float(data.delay_seconds), int(data.max_pages)),
        daemon=True, name=f"gameq-crawl-{run_id}",
    )
    thread.start()
    return {"ok": True, "run": public, "message": "خزش GameQ شروع شد؛ نتیجه در همین صفحه به روز می شود."}


@router.get("/gameq/crawl")
def gameq_crawl_status(actor: User = Depends(admin_user)):
    """Latest run plus a short history so the panel can show progress and results."""
    with _GAMEQ_LOCK:
        runs = [_gameq_public(_GAMEQ_RUNS[key]) for key in reversed(list(_GAMEQ_RUNS.keys()))]
        active_id = _GAMEQ_ACTIVE.get("run_id", "")
        active = _gameq_public(_GAMEQ_RUNS[active_id]) if active_id in _GAMEQ_RUNS else None
    return {"current": active or (runs[0] if runs else None), "runs": runs[:10]}
