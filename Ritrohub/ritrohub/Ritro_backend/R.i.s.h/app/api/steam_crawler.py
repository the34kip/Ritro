"""Admin API and background worker for the Steam most-popular crawler (release 81).

Routes (admin / owner only, audited, rate-limited):

* ``GET   /api/admin/steam-crawler/status``   — persisted settings, live state, last
  run, a short history and the configured Iranian sites;
* ``PATCH /api/admin/steam-crawler/settings`` — the persisted on/off switch (off by
  default), the optional daily window (HH:MM Asia/Tehran), max per run and delay;
* ``POST  /api/admin/steam-crawler/run``      — one single pass now (stops itself at the
  end of the Steam list);
* ``POST  /api/admin/steam-crawler/stop``     — stop the live pass and turn the switch off.

The crawler takes Steam's most-popular list (``steam_sync`` source lists), searches the
Iranian sites for each title (GameQ, Par30Games and P30Day, see ``app.services.steam_crawl``),
and creates one pending draft per confident match with the source link, Steam genres and
the remote Steam art URLs. Release 100: the slow local cover build / image mirroring is
skipped by default (``build_cover=False``) so a pass stays fast; the draft keeps the
trusted remote Steam banner/logo and the cover can be built later from the panel. A game
the site already has — same Steam App ID, same normalised title or same source/site URL,
pending drafts included — is never added again. It never loops forever: one pass covers
the list once, already-present App IDs are filtered out before the per-run cap so later
games are reached on the next pass, and a light scheduler thread starts another pass only
while the switch is on, inside the owner's window and after the cooldown.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api import downloads as downloads_api
from app.api.deps import admin_user
from app.core.rate_limit import limiter
from app.db.session import SessionLocal, get_db
from app.models import DownloadListing, SourceSite, SteamCrawlerRun, SteamCrawlerSettings, User
from app.services import (companies, gallery_media, image_mirror, link_import, par30_steam_map,
                            steam_crawl, steam_import, steam_sync)
from app.services.accounts import audit
from app.services.downloads import (
    DownloadValidationError, clip_words, strip_steam_suffix, validate_listing_payload,
)
from app.services.sources import resolve_or_create_source

router = APIRouter(prefix="/api/admin/steam-crawler", tags=["admin steam crawler"])
log = logging.getLogger("ritro.steam_crawler")

TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))
BODY_FALLBACK = "توضیحات این بازی از روی استیم خوانده نشد؛ متنش را در پنل کامل کن."

_LOCK = threading.Lock()
_ACTIVE: dict = {"run_id": 0, "stop": None, "thread": None}
_SCHED_STOP = threading.Event()
_SCHED_THREAD: threading.Thread | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value) -> str:
    if not value:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _tehran_hhmm() -> str:
    return _now().astimezone(TEHRAN_TZ).strftime("%H:%M")


def _settings_dict(row: SteamCrawlerSettings | None) -> dict:
    if row is None:
        return dict(steam_crawl.SETTINGS_DEFAULTS)
    try:
        return steam_crawl.normalize_settings({
            "enabled": bool(row.enabled),
            "window_start": row.window_start or "",
            "window_end": row.window_end or "",
            "max_per_run": row.max_per_run or steam_crawl.MAX_PER_RUN_DEFAULT,
            "delay_seconds": row.delay_seconds if row.delay_seconds is not None else steam_crawl.DELAY_DEFAULT,
        })
    except ValueError:
        return dict(steam_crawl.SETTINGS_DEFAULTS)


def _settings_public(row: SteamCrawlerSettings | None) -> dict:
    data = _settings_dict(row)
    return {
        **data,
        "updated_at": _iso(row.updated_at) if row is not None else "",
        "updated_by_id": row.updated_by_id if row is not None else None,
    }


def _get_settings(db: Session, *, create: bool = False) -> SteamCrawlerSettings | None:
    row = None
    try:
        row = db.get(SteamCrawlerSettings, 1)
    except Exception:
        row = None
    if row is None and create:
        row = SteamCrawlerSettings(
            id=1,
            enabled=False,
            window_start="",
            window_end="",
            max_per_run=steam_crawl.MAX_PER_RUN_DEFAULT,
            delay_seconds=steam_crawl.DELAY_DEFAULT,
            updated_at=_now(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _run_payload(row: SteamCrawlerRun | None) -> dict | None:
    if row is None:
        return None
    payload = row.payload if isinstance(row.payload, dict) else {}
    return {
        "id": row.id,
        "status": row.status,
        "started_at": _iso(row.started_at),
        "finished_at": _iso(row.finished_at),
        "counts": payload.get("counts") or {},
        "current": payload.get("current") or "",
        "items": payload.get("items") or [],
        "errors": payload.get("errors") or [],
        "sites": payload.get("sites") or [],
        "options": payload.get("options") or {},
        "trigger": payload.get("trigger") or "",
        "error": payload.get("error") or "",
    }


def _recent_runs(db: Session, limit: int = 10) -> list[SteamCrawlerRun]:
    try:
        return (db.query(SteamCrawlerRun)
                  .order_by(SteamCrawlerRun.id.desc())
                  .limit(limit).all())
    except Exception:
        return []


def _active_run_id() -> int:
    thread = _ACTIVE.get("thread")
    if thread is not None and thread.is_alive():
        return int(_ACTIVE.get("run_id") or 0)
    return 0


def _request_stop() -> bool:
    with _LOCK:
        event = _ACTIVE.get("stop")
        thread = _ACTIVE.get("thread")
        if event is not None and thread is not None and thread.is_alive():
            event.set()
            return True
    return False


def _resolve_actor(db: Session, actor_id: int | None) -> User | None:
    actor = db.get(User, int(actor_id)) if actor_id else None
    if actor is not None and actor.is_active:
        return actor
    return (db.query(User)
              .filter(User.role.in_(("owner", "admin")), User.is_active.is_(True))
              .order_by(User.id.asc()).first())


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


def _ensure_source_site(db: Session, name: str, url: str) -> SourceSite:
    """Registry source for a crawl match: by name or url, created once, never duplicated."""
    return resolve_or_create_source(db, name, url)


def _dedupe_index(db: Session) -> dict:
    """Index every existing listing (any status, pending drafts included) for duplicate checks."""
    rows: list[dict] = []
    try:
        query = (db.query(DownloadListing.steam_appid, DownloadListing.title,
                          DownloadListing.source_site_url, DownloadListing.download_parts))
        for appid, title, source_url, parts in query.all():
            urls: list[str] = []
            if source_url:
                urls.append(str(source_url))
            for part in parts or []:
                if isinstance(part, dict):
                    part_url = str(part.get("url") or "").strip()
                    if part_url:
                        urls.append(part_url)
            rows.append({"steam_appid": appid, "title": title or "", "urls": urls})
    except Exception:
        log.exception("steam crawler could not read the listing dedupe index")
    return steam_crawl.build_dedupe_index(rows)


def _create_draft_from_steam(db: Session, actor: User, appid: int, lookup: dict,
                             match: dict, *, build_cover: bool = False) -> DownloadListing:
    """One pending draft from a Steam lookup + an Iranian site match.

    ``build_cover=False`` (the release 100 crawl default) skips the slow local cover
    build and image mirroring: the draft gets the trusted remote Steam banner / logo
    URLs as-is (no image download in the crawl loop). ``build_cover=True`` keeps the old
    pipeline that cuts the square Steam cover and mirrors the banner / logo locally.
    """
    title = clip_words(strip_steam_suffix(lookup.get("name") or ""), 120)
    if len(title) < 3:
        title = clip_words(title + " بازی", 120)
    summary = link_import.clip(lookup.get("summary") or "", 240)
    description = link_import.clip(lookup.get("description") or summary or "", 600)
    body = str(lookup.get("body") or "").strip() or description
    site_name = str(match.get("site_name") or "منبع")
    post_url = str(match.get("url") or "").strip()
    # Par30Games pages carry a Persian description, requirements and versioned download
    # links; merge them when the page can be read (failure leaves Steam's own data).
    post: dict = {}
    try:
        post = steam_crawl.page_info(post_url, str(match.get("site_key") or ""))
    except Exception:
        post = {}
    post_description = str(post.get("description") or "").strip()
    if post_description:
        description = link_import.clip(post_description, 600)
        body = str(post.get("body") or post_description)
    if len(body) < 20:
        body = (body + "\n\n" + BODY_FALLBACK).strip()
    body = link_import.clip(body, 20000)
    archive_password = str(post.get("archive_password") or link_import.par30_password(post_description))[:120]
    req_min = str(post.get("requirements_min") or "").strip() or str(lookup.get("requirements_min") or "")
    req_rec = (str(post.get("requirements_recommended") or "").strip()
               or str(lookup.get("requirements_recommended") or ""))
    screenshots = [str(url).strip() for url in (lookup.get("screenshots") or [])
                   if str(url or "").strip().startswith("https://")]
    images: list[str] = []
    gallery_entries: list[dict] = []
    if build_cover:
        cover = steam_import.download_cover(int(appid), lookup)
        cover_url = str(cover["cover_url"]) if cover.get("ok") and cover.get("cover_url") else ""
        art = steam_import.artwork_urls(int(appid), lookup)
        built = gallery_media.build_gallery(int(appid), lookup, cover_url=cover_url)
        images = list(built.get("images") or [])
        gallery_entries = list(built.get("gallery_media") or [])
        # Release 108: the download server stores the WebP art when configured; keep the
        # old local mirroring only when RIT_MIRROR_IMAGES=1 asks for it.
        if image_mirror.mirror_all_enabled():
            mirrored: list[str] = []
            for url in images:
                text = str(url or "").strip()
                if image_mirror.is_remote_url(text):
                    local = _mirror_local(text)
                    if local:
                        text = local
                if text and text not in mirrored:
                    mirrored.append(text)
            images = mirrored[:6]
        for shot in screenshots:
            if len(images) >= 6:
                break
            if shot not in images:
                images.append(shot)
        images = images[:6]
    else:
        art = steam_import.artwork_urls(int(appid), lookup)
        built = gallery_media.build_gallery(int(appid), lookup)
        images = list(built.get("images") or [])
        gallery_entries = list(built.get("gallery_media") or [])
        if not images:
            images = steam_crawl.external_gallery(art.get("banner_url") or "",
                                                  art.get("logo_url") or "",
                                                  screenshots, limit=6)
    tags = steam_import.genre_tag_names(lookup.get("genres") or [])[:12]
    if not tags:
        tags = link_import.clean_tags(post.get("tags") or [])[:12]
    source_row = _ensure_source_site(db, site_name, str(match.get("site_base") or post_url))
    # Developer first, with a verified Steam CDN logo URL stored on the company (never
    # stored on this server); a tiny/dark/placeholder logo is skipped and left empty.
    company_entries = companies.steam_company_entries(lookup, fetch=companies.fetch_logo_bytes)
    company_payload = [{"name": item["name"], "logo": item.get("logo") or ""}
                       for item in company_entries]
    parts = []
    raw_parts = [part for part in (post.get("download_parts") or [])
                 if str(part.get("url") or "").strip()]
    for index, part in enumerate(raw_parts, 1):
        part_url = str(part.get("url") or "").strip()
        suffix = f" ({index})" if len(raw_parts) > 1 else ""
        base = f"{site_name}: {part.get('label') or 'دانلود'}"
        label = clip_words(base, 60 - len(suffix)) + suffix
        parts.append({"label": label, "url": part_url})
    if not parts:
        return None
    meta = post.get("metadata") if isinstance(post.get("metadata"), dict) else {}
    file_size = str(meta.get("file_size") or "").strip()[:40]
    version = str(post.get("version") or "").strip()[:40]
    groups = post.get("download_groups") or []
    if not version and groups and isinstance(groups[0], dict):
        version = str(groups[0].get("label") or groups[0].get("version") or "").strip()[:40]
    raw = {
        "title": title,
        "kind": "game",
        "summary": summary,
        "description": description,
        "body": body,
        "source_site_name": site_name[:120],
        "source_site_url": post_url,
        "source_site_logo": "",
        "images": images,
        "gallery_media": gallery_entries,
        "requirements_min": req_min[:2000],
        "requirements_recommended": req_rec[:2000],
        "companies": company_payload,
        "download_parts": parts,
        "archive_password": archive_password,
        "tags": tags,
        "contributor_name": (actor.display_name or actor.username)[:80],
        "file_size_label": file_size,
        "file_format": "",
        "version": version,
        "video_url": "",
    }
    clean = validate_listing_payload(raw, require_parts=False)
    clean["steam_appid"] = int(appid)
    company_rows = companies.ensure_steam_companies(db, entries=company_entries)
    row = downloads_api._create_listing(db, None, actor, clean, status="pending",
                                        sources=[source_row],
                                        company_id=company_rows[0].id if company_rows else None)
    try:
        from app.services import steam_import as _steam_import
        if row is not None and not getattr(row, "company_id", None):
            _steam_import.apply_steam_companies(db, row, int(appid))
    except Exception:
        pass
    return row


def _worker(actor_id: int | None, run_db_id: int, options: dict,
            stop_event: threading.Event, trigger: str) -> None:
    db = SessionLocal()
    counts = {"total": 0, "processed": 0, "created": 0, "skipped": 0,
              "failed": 0, "no_match": 0, "already": 0, "no_download": 0}
    items: list[dict] = []
    errors: list[str] = []
    sites_report: list[dict] = []
    site_stats: dict[str, dict] = {}
    current = ""
    status = "done"
    fatal = ""

    def add_error(line: str) -> None:
        text = str(line or "").strip()
        if not text:
            return
        if text not in errors:
            errors.append(text)
        if len(errors) > 40:
            del errors[:-30]

    def note_sites(reports) -> None:
        for rep in reports or []:
            key = str(rep.get("key") or rep.get("name") or "site")
            row = site_stats.get(key)
            if row is None:
                row = {"key": key, "name": str(rep.get("name") or key), "ok": False,
                       "count": 0, "searches": 0, "error": ""}
                site_stats[key] = row
            row["name"] = str(rep.get("name") or row["name"])
            row["searches"] = int(row.get("searches") or 0) + 1
            if rep.get("ok"):
                row["ok"] = True
                row["count"] = int(row.get("count") or 0) + int(rep.get("count") or 0)
            elif rep.get("error"):
                row["error"] = str(rep.get("error"))[:200]
        sites_report[:] = list(site_stats.values())

    def save_run() -> None:
        row = db.get(SteamCrawlerRun, run_db_id)
        if row is None:
            return
        row.payload = {
            "counts": dict(counts),
            "current": current,
            "items": items[-200:],
            "errors": errors[-10:],
            "sites": list(sites_report),
            "options": dict(options),
            "trigger": trigger,
            "error": fatal,
        }
        if status != "running":
            row.status = status
            row.finished_at = _now()
        db.commit()

    try:
        row = db.get(SteamCrawlerRun, run_db_id)
        if row is None:
            return
        row.status = "running"
        save_run()
        actor = _resolve_actor(db, actor_id)
        if actor is None:
            fatal = "حساب مدیر برای ثبت پیش‌نویس‌ها پیدا نشد."
            status = "failed"
            add_error(fatal)
            save_run()
            return

        lists = steam_sync.latest_lists(db)
        appids = steam_crawl.steam_popular_appids(lists)
        if not appids:
            try:
                fresh = steam_sync.collect_steam_lists()
                lists = fresh.get("lists") or {}
                appids = steam_crawl.steam_popular_appids(lists)
                sites_report.append({"key": "steam", "name": "Steam", "ok": bool(appids),
                                     "count": len(appids),
                                     "error": "" if appids else steam_crawl.MESSAGE_NO_STEAM_LIST})
            except Exception as exc:
                add_error(f"Steam: {type(exc).__name__}")
        if not appids:
            fatal = steam_crawl.MESSAGE_NO_STEAM_LIST
            status = "failed"
            add_error(fatal)
            save_run()
            return

        # Release 100: drop the App IDs already on the site (any status) before the
        # per-run cap. Before, the first `max_per_run` App IDs were re-checked every
        # run and skipped as "already there", so later games on the list were never reached.
        index = _dedupe_index(db)
        worklist: list[int] = []
        for raw_appid in appids:
            try:
                appid_value = int(raw_appid)
            except (TypeError, ValueError):
                continue
            if appid_value in index["appids"]:
                continue
            worklist.append(appid_value)
        already_existing = max(0, len(appids) - len(worklist))
        counts["already"] = already_existing
        counts["skipped"] = already_existing

        max_per_run = max(1, min(int(options.get("max_per_run") or steam_crawl.MAX_PER_RUN_DEFAULT),
                                 steam_crawl.MAX_PER_RUN_LIMIT))
        delay = float(options.get("delay_seconds") or steam_crawl.DELAY_DEFAULT)
        build_cover = bool(options.get("build_cover", steam_crawl.BUILD_COVER_DEFAULT))
        batch = worklist[:max_per_run]
        counts["total"] = len(batch)
        save_run()

        stopped = False
        for appid in batch:
            if stop_event.is_set():
                stopped = True
                break
            counts["processed"] += 1
            current = f"Steam {appid}"
            try:
                if appid in index["appids"]:
                    counts["skipped"] += 1
                    counts["already"] += 1
                    current = f"Steam {appid}: از قبل در سایت هست"
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                lookup = steam_import.lookup(int(appid))
                if not lookup.get("ok"):
                    counts["failed"] += 1
                    add_error(f"Steam {appid}: {lookup.get('error') or 'خوانده نشد'}")
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                title = str(lookup.get("name") or "").strip()
                current = f"{title} (Steam {appid})"
                save_run()
                reason = steam_crawl.duplicate_reason(index, appid=appid, title=title)
                if reason:
                    counts["skipped"] += 1
                    counts["already"] += 1
                    current = f"{title} (Steam {appid}): از قبل در سایت هست"
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                search = steam_crawl.search_iranian_sites(title)
                note_sites(search.get("sites"))
                for line in search.get("errors") or []:
                    add_error(line)
                match = search.get("match")
                if not match or not match.get("url"):
                    counts["skipped"] += 1
                    counts["no_match"] += 1
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                post_url = str(match["url"]).strip()
                # Release 108: a post the Par30 matcher already resolved takes its Steam
                # App ID from the map; the iterated App ID is overridden and its lookup
                # is refetched for the title, art and gallery before the dedupe check.
                effective_appid = int(appid)
                mapped_appid = par30_steam_map.appid_for(url=post_url, title=title)
                if mapped_appid and int(mapped_appid) != effective_appid:
                    mapped_lookup = steam_import.lookup(int(mapped_appid))
                    if mapped_lookup.get("ok"):
                        effective_appid = int(mapped_appid)
                        lookup = mapped_lookup
                        title = str(lookup.get("name") or title).strip()
                        current = f"{title} (Steam {effective_appid})"
                        save_run()
                # Re-read the index right before writing: a listing (or pending draft)
                # added while this run was searching is respected too.
                index = _dedupe_index(db)
                reason = steam_crawl.duplicate_reason(index, appid=effective_appid,
                                                      title=title, url=post_url)
                if reason:
                    counts["skipped"] += 1
                    counts["already"] += 1
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                draft = _create_draft_from_steam(db, actor, effective_appid, lookup, match,
                                                 build_cover=build_cover)
                if draft is None:
                    counts["skipped"] += 1
                    counts["no_download"] = int(counts.get("no_download") or 0) + 1
                    add_error(f"{title}: لینک دانلود زنده پیدا نشد")
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                counts["created"] += 1
                steam_crawl.add_to_dedupe_index(index, appid=effective_appid, title=draft.title,
                                                urls=[post_url])
                items.append({
                    "appid": effective_appid, "listing_id": draft.id, "slug": draft.slug,
                    "title": draft.title, "url": post_url,
                    "site": match.get("site_name") or "", "score": match.get("score") or 0,
                })
                try:
                    audit(db, actor.id, "admin.steam_crawler_draft", None,
                          f"appid {effective_appid} listing {draft.id} from {match.get('site_name')}")
                except Exception:
                    try:
                        db.rollback()
                    except Exception:
                        pass
            except Exception as exc:
                try:
                    db.rollback()
                except Exception:
                    pass
                counts["failed"] += 1
                message = getattr(exc, "message", "") or type(exc).__name__
                add_error(f"{current or appid}: {message}")
            current = ""
            save_run()
            if delay > 0 and stop_event.wait(delay):
                stopped = True
                break
            if stop_event.is_set():
                stopped = True
                break
        if stopped:
            status = "stopped"
            current = ""
        else:
            status = "done"
        save_run()
        try:
            audit(db, actor.id, "admin.steam_crawler_done", None,
                  f"run {run_db_id}: created {counts['created']}, skipped {counts['skipped']}, "
                  f"failed {counts['failed']}, processed {counts['processed']}")
            db.commit()
        except Exception:
            pass
    except Exception as exc:
        log.exception("steam crawler worker failed")
        try:
            db.rollback()
        except Exception:
            pass
        status = "failed"
        fatal = f"{type(exc).__name__}: {exc}"
        add_error("اجرای کراولر با خطا متوقف شد.")
        try:
            save_run()
        except Exception:
            pass
    finally:
        try:
            db.close()
        except Exception:
            pass
        with _LOCK:
            if _ACTIVE.get("run_id") == run_db_id:
                _ACTIVE["run_id"] = 0
                _ACTIVE["stop"] = None
                _ACTIVE["thread"] = None


def start_run(db: Session, actor_id: int | None, *, options: dict | None = None,
              trigger: str = "manual") -> SteamCrawlerRun | None:
    """Start one pass in a background thread. Returns None when one is already running."""
    with _LOCK:
        thread = _ACTIVE.get("thread")
        if thread is not None and thread.is_alive():
            return None
        _ACTIVE["run_id"] = -1
    opts = dict(steam_crawl.SETTINGS_DEFAULTS)
    opts["build_cover"] = steam_crawl.BUILD_COVER_DEFAULT
    if isinstance(options, dict):
        keys = tuple(steam_crawl.SETTINGS_DEFAULTS) + ("build_cover",)
        opts.update({key: options[key] for key in keys if key in options})
    run = SteamCrawlerRun(
        status="running",
        actor_id=actor_id,
        started_at=_now(),
        payload={
            "counts": {"total": 0, "processed": 0, "created": 0,
                       "skipped": 0, "failed": 0, "no_match": 0, "already": 0, "no_download": 0},
            "current": "", "items": [], "errors": [], "sites": [],
            "options": dict(opts), "trigger": trigger, "error": "",
        },
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    stop_event = threading.Event()
    thread = threading.Thread(
        target=_worker,
        args=(actor_id, run.id, opts, stop_event, trigger),
        daemon=True, name=f"steam-crawler-{run.id}",
    )
    with _LOCK:
        _ACTIVE["run_id"] = run.id
        _ACTIVE["stop"] = stop_event
        _ACTIVE["thread"] = thread
    thread.start()
    return run


def _cooldown_ready(db: Session) -> bool:
    try:
        last = (db.query(SteamCrawlerRun)
                  .filter(SteamCrawlerRun.status != "running")
                  .order_by(SteamCrawlerRun.id.desc()).first())
    except Exception:
        last = None
    if last is None or last.finished_at is None:
        return True
    finished = last.finished_at
    if finished.tzinfo is None:
        finished = finished.replace(tzinfo=timezone.utc)
    return (_now() - finished) >= timedelta(minutes=steam_crawl.COOLDOWN_MINUTES)


def scheduler_tick(db: Session | None = None) -> str:
    """One scheduler check; returns the decision taken (for the tests and logs)."""
    own_db = db is None
    session = SessionLocal() if own_db else db
    decision = "idle"
    try:
        row = _get_settings(session, create=False)
        if row is None or not bool(row.enabled):
            return "idle"
        settings = _settings_dict(row)
        in_window = steam_crawl.window_allows(_tehran_hhmm(), settings["window_start"],
                                              settings["window_end"])
        running = _active_run_id() != 0
        decision = steam_crawl.scheduler_decision(
            enabled=bool(settings["enabled"]), running=running, in_window=in_window,
            cooldown_ready=_cooldown_ready(session),
        )
        if decision == "stop":
            _request_stop()
        elif decision == "start":
            started = start_run(session, row.updated_by_id, options=settings, trigger="schedule")
            if started is None:
                decision = "idle"
        return decision
    except Exception:
        log.exception("steam crawler scheduler tick failed")
        return "idle"
    finally:
        if own_db:
            try:
                session.close()
            except Exception:
                pass


def _scheduler_loop() -> None:
    while not _SCHED_STOP.wait(60):
        try:
            scheduler_tick()
        except Exception:
            log.exception("steam crawler scheduler loop error")


def start_scheduler() -> threading.Thread:
    global _SCHED_THREAD
    _SCHED_STOP.clear()
    _SCHED_THREAD = threading.Thread(target=_scheduler_loop, daemon=True,
                                     name="steam-crawler-scheduler")
    _SCHED_THREAD.start()
    return _SCHED_THREAD


def stop_scheduler() -> None:
    _SCHED_STOP.set()


# --- API ---------------------------------------------------------------------------

class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    window_start: str | None = Field(default=None, max_length=5)
    window_end: str | None = Field(default=None, max_length=5)
    max_per_run: int | None = Field(default=None, ge=1, le=steam_crawl.MAX_PER_RUN_LIMIT)
    delay_seconds: float | None = Field(default=None, ge=steam_crawl.DELAY_MIN,
                                         le=steam_crawl.DELAY_MAX)


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_per_run: int | None = Field(default=None, ge=1, le=steam_crawl.MAX_PER_RUN_LIMIT)
    build_cover: bool | None = None


def _status_payload(db: Session) -> dict:
    row = _get_settings(db, create=False)
    settings = _settings_public(row)
    running = _active_run_id() != 0
    history = [_run_payload(item) for item in _recent_runs(db, 10)]
    history = [item for item in history if item]
    latest = history[0] if history else None
    current = latest if running and latest else (latest if running else None)
    return {
        "settings": settings,
        "running": running,
        "current": current,
        "last": latest,
        "history": history,
        "sites": steam_crawl.site_public(),
        "options": {
            "max_per_run_default": steam_crawl.MAX_PER_RUN_DEFAULT,
            "max_per_run_limit": steam_crawl.MAX_PER_RUN_LIMIT,
            "delay_default": steam_crawl.DELAY_DEFAULT,
            "delay_min": steam_crawl.DELAY_MIN,
            "delay_max": steam_crawl.DELAY_MAX,
            "cooldown_minutes": steam_crawl.COOLDOWN_MINUTES,
            "build_cover_default": steam_crawl.BUILD_COVER_DEFAULT,
            "message_no_site": steam_crawl.MESSAGE_NO_SITE_RESULT,
        },
        "server_time": _tehran_hhmm(),
    }


@router.get("/status")
def crawler_status(actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Persisted settings, live state, last run and history for the panel."""
    return _status_payload(db)


@router.patch("/settings")
def update_settings(data: SettingsIn, request: Request,
                    actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    limiter.check(request, bucket="steam-crawler-settings", limit=120, window_seconds=3600)
    row = _get_settings(db, create=True)
    current = _settings_dict(row)
    patch = data.model_dump(exclude_unset=True)
    try:
        clean = steam_crawl.normalize_settings(patch, current)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    row.enabled = clean["enabled"]
    row.window_start = clean["window_start"]
    row.window_end = clean["window_end"]
    row.max_per_run = clean["max_per_run"]
    row.delay_seconds = clean["delay_seconds"]
    row.updated_by_id = actor.id
    row.updated_at = _now()
    audit(db, actor.id, "admin.steam_crawler_settings", request,
          f"enabled {clean['enabled']} window {clean['window_start'] or '-'}..{clean['window_end'] or '-'}")
    db.commit()
    message = "تنظیمات کراولر ذخیره شد."
    if not clean["enabled"]:
        if _request_stop():
            message = "کراولر خاموش شد و اجرای فعلی متوقف شد."
    else:
        if _active_run_id() == 0:
            in_window = steam_crawl.window_allows(_tehran_hhmm(), clean["window_start"],
                                                  clean["window_end"])
            ready = _cooldown_ready(db)
            decision = steam_crawl.scheduler_decision(
                enabled=True, running=False, in_window=in_window, cooldown_ready=ready)
            if decision == "start":
                started = start_run(db, actor.id, options=clean, trigger="toggle")
                message = "کراولر روشن شد و اجرا شروع شد." if started else message
            elif not in_window:
                message = "کراولر روشن شد؛ بیرون از بازه زمانی است و در بازه شروع می‌شود."
            else:
                message = "کراولر روشن شد؛ پس از پایان فاصله انتظار اجرای بعدی شروع می‌شود."
    payload = _status_payload(db)
    payload["message"] = message
    return payload


@router.post("/run", status_code=202)
def run_once(data: RunIn | None = None, request: Request = None,
             actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """One single pass right now; it ends itself at the end of the Steam list."""
    if request is not None:
        limiter.check(request, bucket="steam-crawler-run", limit=30, window_seconds=3600)
    row = _get_settings(db, create=True)
    options = _settings_dict(row)
    if data is not None and data.max_per_run:
        options["max_per_run"] = int(data.max_per_run)
    if data is not None and data.build_cover is not None:
        options["build_cover"] = bool(data.build_cover)
    started = start_run(db, actor.id, options=options, trigger="one_off")
    if started is None:
        raise HTTPException(status_code=409,
                            detail="یک اجرای کراولر همین حالا در جریان است؛ اول متوقفش کن.")
    if request is not None:
        audit(db, actor.id, "admin.steam_crawler_start", request,
              f"run {started.id} max {options.get('max_per_run')}")
        db.commit()
    payload = _status_payload(db)
    payload["run"] = _run_payload(started)
    payload["message"] = "کراولر شروع شد؛ در پایان فهرست خودش متوقف می‌شود."
    return payload


@router.post("/stop")
def stop_crawler(request: Request, actor: User = Depends(admin_user),
                 db: Session = Depends(get_db)):
    """Stop the live pass and persist the off switch, so nothing starts again."""
    limiter.check(request, bucket="steam-crawler-stop", limit=60, window_seconds=3600)
    row = _get_settings(db, create=True)
    row.enabled = False
    row.updated_by_id = actor.id
    row.updated_at = _now()
    stopped = _request_stop()
    audit(db, actor.id, "admin.steam_crawler_stop", request, "stopped" if stopped else "already idle")
    db.commit()
    payload = _status_payload(db)
    payload["message"] = "کراولر خاموش شد و اجرای فعلی متوقف شد." if stopped else "کراولر خاموش است."
    return payload


# --- Par30Games -> Steam App ID map (release 108) ------------------------------------

PAR30_MAP_LOCK = threading.Lock()
_PAR30_MAP_REFRESH: dict = {
    "running": False, "started_at": "", "finished_at": "",
    "returncode": None, "output": "", "error": "",
}
PAR30_MAP_DEFAULTS = {"limit": 60, "pages": 1, "threshold": 85, "delay": 1.0}


class Par30MapRefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int | None = Field(default=None, ge=1, le=500)
    pages: int | None = Field(default=None, ge=1, le=20)
    threshold: int | None = Field(default=None, ge=50, le=100)
    delay: float | None = Field(default=None, ge=0.0, le=10.0)


def _par30_map_public() -> dict:
    info = par30_steam_map.status()
    with PAR30_MAP_LOCK:
        info["refresh"] = dict(_PAR30_MAP_REFRESH)
    return info


def _run_par30_matcher(limit: int, pages: int, threshold: int, delay: float) -> None:
    """Run scripts/match_par30_steam.py once (subprocess) and record its outcome."""
    script = par30_steam_map.BACKEND_ROOT / "scripts" / "match_par30_steam.py"
    out_path = par30_steam_map.default_map_path()
    cmd = [sys.executable, str(script),
           "--limit", str(int(limit)), "--pages", str(int(pages)),
           "--threshold", str(int(threshold)), "--delay", str(float(delay)),
           "--out", str(out_path)]
    try:
        proc = subprocess.run(cmd, cwd=str(par30_steam_map.BACKEND_ROOT),
                              capture_output=True, text=True, timeout=900)
        output = "\n".join(part for part in ((proc.stdout or "").strip(),
                                              (proc.stderr or "").strip()) if part)
        with PAR30_MAP_LOCK:
            _PAR30_MAP_REFRESH.update({
                "running": False,
                "finished_at": _iso(_now()),
                "returncode": int(proc.returncode),
                "output": output[-2000:],
                "error": "" if proc.returncode == 0 else f"اسکریپت با کد {proc.returncode} تمام شد.",
            })
    except Exception as exc:
        with PAR30_MAP_LOCK:
            _PAR30_MAP_REFRESH.update({
                "running": False,
                "finished_at": _iso(_now()),
                "returncode": None,
                "output": "",
                "error": f"{type(exc).__name__}: {exc}"[:300],
            })


@router.get("/par30-map")
def par30_map_status(actor: User = Depends(admin_user)):
    """Status and a short sample of the Par30Games -> Steam App ID map."""
    return _par30_map_public()


@router.post("/par30-map/refresh", status_code=202)
def par30_map_refresh(data: Par30MapRefreshIn | None = None, request: Request = None,
                      actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Run the Par30 -> Steam matcher now in a background thread; one run at a time."""
    if request is not None:
        limiter.check(request, bucket="steam-crawler-par30-map", limit=20, window_seconds=3600)
    script = par30_steam_map.BACKEND_ROOT / "scripts" / "match_par30_steam.py"
    if not script.exists():
        raise HTTPException(status_code=404, detail="اسکریپت تطبیق Par30 به Steam پیدا نشد.")
    options = dict(PAR30_MAP_DEFAULTS)
    if data is not None:
        patch = data.model_dump(exclude_unset=True, exclude_none=True)
        options.update({key: value for key, value in patch.items() if value is not None})
    with PAR30_MAP_LOCK:
        if _PAR30_MAP_REFRESH.get("running"):
            raise HTTPException(status_code=409,
                                detail="به\u200cروزرسانی نقشه Par30 همین حالا در جریان است.")
        _PAR30_MAP_REFRESH.update({
            "running": True, "started_at": _iso(_now()), "finished_at": "",
            "returncode": None, "output": "", "error": "",
        })
    thread = threading.Thread(
        target=_run_par30_matcher,
        args=(options["limit"], options["pages"], options["threshold"], options["delay"]),
        daemon=True, name="par30-steam-map",
    )
    thread.start()
    try:
        audit(db, actor.id, "admin.steam_crawler_par30_map", request, "refresh started")
        db.commit()
    except Exception:
        pass
    payload = _par30_map_public()
    payload["message"] = "به\u200cروزرسانی نقشه Par30 به Steam شروع شد؛ نتیجه در همین بخش دیده می\u200cشود."
    return payload


__all__ = ["router", "scheduler_tick", "start_run", "start_scheduler", "stop_scheduler"]
