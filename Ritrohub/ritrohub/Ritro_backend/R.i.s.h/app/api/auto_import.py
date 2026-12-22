"""Admin API and background worker for the automatic Par30Games -> Steam importer (release 109).

Routes (admin / owner only, audited, rate-limited):

* ``GET  /api/admin/auto-import/status``  — live state, last run, recent runs log, the saved
  map summary and the options/limits the panel draws;
* ``POST /api/admin/auto-import/match``   — step 1 only: walk the chosen Par30Games compact
  pages, match titles to Steam App IDs and update the saved map;
* ``POST /api/admin/auto-import/start``   — both steps: match (reusing the saved map for
  posts it already knows) and then create pending draft listings with the existing Steam
  crawler pipeline (dedupe by App ID / title / site URL);
* ``POST /api/admin/auto-import/stop``    — stop the live run;
* ``POST /api/admin/auto-import/import-file`` — bulk import a Par30Games extraction JSON
  file (server path or inline ``records``) as pending draft listings with
  ``app.services.par30_json_import`` (dedupe by App ID / URL / title, optional update).

Progress and the recent runs log live in ``app_settings`` (``auto_import_state``,
``auto_import_runs``, ``auto_import_map``) so the panel polls one endpoint and the history
survives a restart. The pure page walk, matching and map merge are in
``app.services.auto_import``.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api import steam_crawler as crawler_api
from app.api.deps import admin_user
from app.core.rate_limit import limiter
from app.db.session import SessionLocal, get_db
from app.models import AppSetting, User
from app.services import auto_import as svc
from app.services import link_import, par30_json_import, steam_crawl, steam_import
from app.services.accounts import audit

router = APIRouter(prefix="/api/admin/auto-import", tags=["admin auto import"])
log = logging.getLogger("ritro.auto_import")

TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))

KEY_STATE = "auto_import_state"
KEY_RUNS = "auto_import_runs"
KEY_MAP = "auto_import_map"

IMPORT_FILE_MAX_RECORDS = 5000
IMPORT_FILE_MAX_BYTES = 50 * 1024 * 1024

_LOCK = threading.Lock()
_ACTIVE: dict = {"run_id": "", "stop": None, "thread": None}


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


# --- app_settings storage ---------------------------------------------------------------

def _read_setting(db: Session, key: str) -> str:
    try:
        row = db.get(AppSetting, key)
    except Exception:
        return ""
    if row is None or row.value is None:
        return ""
    return str(row.value)


def _write_setting(db: Session, key: str, value: str, actor_id: int | None = None) -> None:
    now = _now()
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value, updated_by=actor_id, updated_at=now)
        db.add(row)
    else:
        row.value = value
        row.updated_by = actor_id
        row.updated_at = now
    db.commit()


def _read_state(db: Session) -> dict:
    return svc.parse_state(_read_setting(db, KEY_STATE))


def _read_runs(db: Session) -> list[dict]:
    return svc.parse_runs(_read_setting(db, KEY_RUNS))


def _load_map(db: Session) -> dict:
    stored = svc.parse_map_payload(_read_setting(db, KEY_MAP))
    if stored["matches"]:
        return stored
    # Seed from the file the matcher script (or an earlier build) wrote, when present.
    try:
        from app.services import par30_steam_map
        file_map = par30_steam_map.load_map()
        if file_map.get("matches"):
            return svc.parse_map_payload({
                "generated_at": file_map.get("generated_at") or "",
                "count": file_map.get("count") or 0,
                "matches": file_map.get("matches") or [],
            })
    except Exception:
        pass
    return stored


def _write_map_file(payload: dict) -> None:
    """Best-effort mirror of the map into data/par30_steam_map.json for the crawler/scripts."""
    try:
        from app.services import par30_steam_map
        path = par30_steam_map.default_map_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        log.exception("auto import could not write the map file")


def _save_map(db: Session, payload: dict, actor_id: int | None) -> None:
    _write_setting(db, KEY_MAP, json.dumps(payload, ensure_ascii=False), actor_id)
    _write_map_file(payload)


def _save_state(db: Session, state: dict, actor_id: int | None) -> None:
    _write_setting(db, KEY_STATE, json.dumps(state, ensure_ascii=False), actor_id)


# --- live worker bookkeeping ------------------------------------------------------------

def _active_run_id() -> str:
    thread = _ACTIVE.get("thread")
    if thread is not None and thread.is_alive():
        return str(_ACTIVE.get("run_id") or "")
    return ""


def _request_stop() -> bool:
    with _LOCK:
        event = _ACTIVE.get("stop")
        thread = _ACTIVE.get("thread")
        if event is not None and thread is not None and thread.is_alive():
            event.set()
            return True
    return False


# --- worker -----------------------------------------------------------------------------

def _worker(actor_id: int | None, run_id: str, mode: str, options: dict,
            started_at: str, stop_event: threading.Event) -> None:
    db = SessionLocal()
    state = svc.new_state(run_id, mode, options, started_at=started_at)
    counts = state["counts"]
    stopped = False

    def add_error(line: str) -> None:
        text = str(line or "").strip()
        if not text:
            return
        if text not in state["errors"]:
            state["errors"].append(text)
        if len(state["errors"]) > 30:
            del state["errors"][:-20]

    def save() -> None:
        _save_state(db, state, actor_id)

    def finish(status: str, error: str = "") -> None:
        state["status"] = status
        state["running"] = False
        state["finished_at"] = _iso(_now())
        state["current"] = ""
        state["stage"] = ""
        if error:
            state["error"] = error
        save()
        try:
            runs = _read_runs(db)
            runs = svc.append_run(runs, svc.run_summary(state))
            _write_setting(db, KEY_RUNS, json.dumps(runs, ensure_ascii=False), actor_id)
        except Exception:
            log.exception("auto import could not append the run history")

    try:
        state["stage"] = "match"
        state["running"] = True
        save()

        # --- step 1: match Par30Games compact pages to Steam ---
        matcher = svc.load_matcher()
        base_url = svc.source_url(options["source"])

        def on_page(info):
            state["current"] = (
                f"خواندن صفحه {info['page']} از {info['page_to']} ({info['collected']} پست)"
            )
            counts["posts"] = int(info.get("collected") or 0)
            save()
            return stop_event.is_set()

        collected = svc.collect_posts(
            base_url, options["page_from"], options["page_to"], limit=options["limit"],
            get_page=link_import.fetch_page, parse_posts=matcher.parse_post_links,
            on_page=on_page,
        )
        for line in collected.get("errors") or []:
            add_error(line)
        posts = list(collected.get("posts") or [])
        counts["posts"] = len(posts)
        if collected.get("stopped") or stop_event.is_set():
            stopped = True
        if not posts:
            add_error("پستی در صفحه‌های انتخاب‌شده پیدا نشد.")

        existing_map = _load_map(db)
        result = {"matches": [], "unmatched": [], "errors": [], "stopped": stopped}
        if not stopped and posts:
            known = {} if options.get("rematch") else svc.known_map(existing_map["matches"])
            search_fn = getattr(matcher, "steam_search", None)
            details_fn = getattr(matcher, "steam_details", None)

            def search(term):
                if not callable(search_fn):
                    raise RuntimeError("جست‌وجوی استیم در مچر پیدا نشد.")
                return search_fn(term)

            def fetch_details(appid):
                if not callable(details_fn):
                    raise RuntimeError("بررسی appdetails در مچر پیدا نشد.")
                return details_fn(int(appid))

            def on_progress(info):
                title = str(info.get("title") or "")
                state["current"] = (
                    f"{title} ({info['index']}/{info['total']})" if title
                    else f"پست {info['index']} از {info['total']}"
                )
                counts["matched"] = int(info.get("matched_total") or 0)
                counts["unmatched"] = int(info.get("unmatched_total") or 0)
                save()
                if stop_event.is_set():
                    return True
                if info.get("source") == "map":
                    return False
                delay = float(options.get("delay") or 0)
                if delay > 0 and stop_event.wait(delay):
                    return True
                return False

            result = svc.match_posts(
                posts, threshold=options["threshold"], details=options["details"],
                matcher=matcher, search=search, fetch_details=fetch_details,
                known=known, on_progress=on_progress,
            )
            for line in result.get("errors") or []:
                add_error(line)
            counts["matched"] = len(result["matches"])
            counts["unmatched"] = len(result["unmatched"])
            if result.get("stopped") or stop_event.is_set():
                stopped = True

        map_payload = svc.merge_map(
            existing_map, result.get("matches") or [],
            fresh_unmatched=result.get("unmatched") or [],
            generated_at=_iso(_now()), sources=collected.get("sources") or [],
            threshold=options["threshold"],
        )
        _save_map(db, map_payload, actor_id)
        state["map"] = svc.map_summary(map_payload)
        state["current"] = ""
        save()

        if mode == "match" or stopped:
            status = "stopped" if stopped else "done"
            finish(status)
            try:
                if actor_id:
                    audit(db, actor_id, "admin.auto_import_done", None,
                          f"run {run_id} ({mode}): posts {counts['posts']}, matched {counts['matched']}, "
                          f"unmatched {counts['unmatched']}")
                    db.commit()
            except Exception:
                try:
                    db.rollback()
                except Exception:
                    pass
            return

        # --- step 2: create draft listings from Steam + Par30Games data ---
        state["stage"] = "draft"
        save()

        actor = crawler_api._resolve_actor(db, actor_id)
        if actor is None:
            raise RuntimeError("حساب مدیر برای ثبت پیش‌نویس‌ها پیدا نشد.")
        index = crawler_api._dedupe_index(db)
        delay = float(options.get("delay") or 0)

        # Drop the rows already on the site (any status, pending drafts included) before
        # the per-run cap, so a second run reaches the next games on the map instead of
        # re-checking the first `max_games` rows forever.
        worklist: list[dict] = []
        already = 0
        for row in map_payload["matches"]:
            try:
                row_appid = int(row.get("appid") or 0)
            except (TypeError, ValueError):
                continue
            row_title = str(row.get("steam_name") or row.get("title") or "").strip()
            reason = steam_crawl.duplicate_reason(
                index, appid=row_appid, title=str(row.get("title") or row_title),
                url=str(row.get("url") or ""))
            if not reason:
                reason = steam_crawl.duplicate_reason(index, appid=row_appid, title=row_title)
            if reason:
                already += 1
                continue
            worklist.append(row)
        counts["skipped"] = already
        targets = worklist[: max(1, int(options["max_games"]))]
        counts["total"] = len(targets)
        save()

        for row in targets:
            if stop_event.is_set():
                stopped = True
                break
            counts["processed"] += 1
            appid = int(row["appid"])
            title = str(row.get("steam_name") or row.get("title") or "").strip()
            url = str(row.get("url") or "").strip()
            state["current"] = f"{title} (Steam {appid})"
            save()
            try:
                reason = steam_crawl.duplicate_reason(
                    index, appid=appid, title=str(row.get("title") or title), url=url)
                if not reason:
                    reason = steam_crawl.duplicate_reason(index, appid=appid, title=title)
                if reason:
                    counts["skipped"] += 1
                else:
                    lookup = steam_import.lookup(appid)
                    if not lookup.get("ok"):
                        counts["failed"] += 1
                        add_error(f"Steam {appid}: {lookup.get('error') or 'خوانده نشد'}")
                    else:
                        match = {
                            "site_key": "par30games",
                            "site_name": "Par30Games",
                            "site_base": "https://par30games.net",
                            "url": url,
                            "title": str(row.get("title") or title),
                            "score": row.get("score") or 0,
                        }
                        draft = crawler_api._create_draft_from_steam(
                            db, actor, appid, lookup, match,
                            build_cover=bool(options.get("build_cover")),
                        )
                        counts["created"] += 1
                        state["items"].append({
                            "appid": appid, "listing_id": draft.id, "slug": draft.slug,
                            "title": draft.title, "url": url, "site": "Par30Games",
                            "score": row.get("score") or 0,
                        })
                        steam_crawl.add_to_dedupe_index(
                            index, appid=appid, title=draft.title, urls=[url])
                        try:
                            audit(db, actor.id, "admin.auto_import_draft", None,
                                  f"appid {appid} listing {draft.id} from Par30Games")
                            db.commit()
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
                add_error(f"{state.get('current') or appid}: "
                          f"{getattr(exc, 'message', '') or exc or type(exc).__name__}")
            state["current"] = ""
            save()
            if delay > 0 and stop_event.wait(delay):
                stopped = True
                break
            if stop_event.is_set():
                stopped = True
                break

        finish("stopped" if stopped else "done")
        try:
            if actor_id:
                audit(db, actor_id, "admin.auto_import_done", None,
                      f"run {run_id} ({mode}): created {counts['created']}, skipped {counts['skipped']}, "
                      f"failed {counts['failed']}, processed {counts['processed']}")
                db.commit()
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
    except Exception as exc:
        log.exception("auto import worker failed")
        try:
            db.rollback()
        except Exception:
            pass
        fatal = getattr(exc, "message", "") or f"{type(exc).__name__}: {exc}"
        add_error("اجرای کراول خودکار با خطا متوقف شد.")
        try:
            finish("failed", error=fatal)
        except Exception:
            log.exception("auto import could not save the failed state")
    finally:
        try:
            db.close()
        except Exception:
            pass
        with _LOCK:
            if _ACTIVE.get("run_id") == run_id:
                _ACTIVE["run_id"] = ""
                _ACTIVE["stop"] = None
                _ACTIVE["thread"] = None


# --- API --------------------------------------------------------------------------------

class OptionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str | None = Field(default=None, max_length=300)
    page_from: int | None = Field(default=None, ge=svc.LIMITS["page_min"], le=svc.LIMITS["page_max"])
    page_to: int | None = Field(default=None, ge=svc.LIMITS["page_min"], le=svc.LIMITS["page_max"])
    limit: int | None = Field(default=None, ge=svc.LIMITS["limit_min"], le=svc.LIMITS["limit_max"])
    max_games: int | None = Field(default=None, ge=svc.LIMITS["max_games_min"],
                                  le=svc.LIMITS["max_games_max"])
    threshold: int | None = Field(default=None, ge=svc.LIMITS["threshold_min"],
                                  le=svc.LIMITS["threshold_max"])
    delay: float | None = Field(default=None, ge=svc.LIMITS["delay_min"], le=svc.LIMITS["delay_max"])
    details: bool | None = None
    build_cover: bool | None = None
    rematch: bool | None = None


def _map_public(db: Session) -> dict:
    payload = _load_map(db)
    info = svc.map_summary(payload)
    info["sample"] = svc.map_sample(payload, 20)
    try:
        from app.services import par30_steam_map
        path = par30_steam_map.default_map_path()
        info["file_path"] = str(path)
        info["file_exists"] = path.exists()
    except Exception:
        info["file_path"] = ""
        info["file_exists"] = False
    try:
        updated = db.get(AppSetting, KEY_MAP)
        info["updated_at"] = _iso(updated.updated_at) if updated is not None else ""
    except Exception:
        info["updated_at"] = ""
    return info


def _status_payload(db: Session) -> dict:
    state = _read_state(db)
    live = _active_run_id() != ""
    shown = None
    if state.get("id"):
        shown = dict(state)
        if shown.get("running") and not live:
            # The server restarted (or a previous worker died) mid-run: show it as failed
            # instead of leaving the panel stuck on "running".
            shown["running"] = False
            shown["status"] = "failed"
            shown["error"] = shown.get("error") or "اجرای قبلی نیمه راه قطع شد."
    history = _read_runs(db)
    return {
        "running": live,
        "state": shown,
        "last": shown,
        "history": history[:svc.RUN_HISTORY_LIMIT],
        "map": _map_public(db),
        "sources": svc.SOURCES,
        "options": {
            "defaults": dict(svc.DEFAULT_OPTIONS),
            "limits": dict(svc.LIMITS),
            "source_url": svc.DEFAULT_SOURCE_URL,
        },
        "last_options": shown.get("options") if shown and shown.get("options") else dict(svc.DEFAULT_OPTIONS),
        "server_time": _tehran_hhmm(),
    }


def start_run(db: Session, actor: User, options_raw: dict | None, mode: str) -> dict:
    """Start one background run (``match`` or ``full``); returns the new run state."""
    with _LOCK:
        thread = _ACTIVE.get("thread")
        if thread is not None and thread.is_alive():
            raise HTTPException(status_code=409,
                                detail="یک اجرای کراول خودکار همین حالا در جریان است؛ اول متوقفش کن.")
    current = _read_state(db).get("options") or {}
    try:
        options = svc.normalize_options(options_raw or {}, current)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    run_id = uuid4().hex[:12]
    started_at = _iso(_now())
    state = svc.new_state(run_id, mode, options, started_at=started_at)
    _save_state(db, state, actor.id)
    stop_event = threading.Event()
    thread = threading.Thread(
        target=_worker,
        args=(actor.id, run_id, mode, options, started_at, stop_event),
        daemon=True, name=f"auto-import-{run_id}",
    )
    with _LOCK:
        _ACTIVE["run_id"] = run_id
        _ACTIVE["stop"] = stop_event
        _ACTIVE["thread"] = thread
    thread.start()
    return state


@router.get("/status")
def auto_import_status(actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Live state, last run, recent runs log, saved map and option limits for the panel."""
    return _status_payload(db)


@router.post("/match", status_code=202)
def auto_import_match(data: OptionsIn | None = None, request: Request = None,
                      actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Step 1 only: match the chosen Par30Games pages to Steam and update the map."""
    if request is not None:
        limiter.check(request, bucket="auto-import-match", limit=20, window_seconds=3600)
    raw = data.model_dump(exclude_unset=True) if data is not None else {}
    state = start_run(db, actor, raw, mode="match")
    if request is not None:
        audit(db, actor.id, "admin.auto_import_match", request,
              f"run {state['id']} options {json.dumps(state.get('options'), ensure_ascii=False)}")
        db.commit()
    payload = _status_payload(db)
    payload["run"] = state
    payload["message"] = "مچ عنوان‌ها با استیم شروع شد؛ نقشه در پایان به‌روز می‌شود."
    return payload


@router.post("/start", status_code=202)
def auto_import_start(data: OptionsIn | None = None, request: Request = None,
                      actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Both steps: match to Steam, then create pending draft listings from the matched rows."""
    if request is not None:
        limiter.check(request, bucket="auto-import-start", limit=20, window_seconds=3600)
    raw = data.model_dump(exclude_unset=True) if data is not None else {}
    state = start_run(db, actor, raw, mode="full")
    if request is not None:
        audit(db, actor.id, "admin.auto_import_start", request,
              f"run {state['id']} options {json.dumps(state.get('options'), ensure_ascii=False)}")
        db.commit()
    payload = _status_payload(db)
    payload["run"] = state
    payload["message"] = "کراول خودکار شروع شد؛ اول مچ با استیم و بعد ساختن پیش‌نویس‌ها."
    return payload


@router.post("/stop")
def auto_import_stop(request: Request, actor: User = Depends(admin_user),
                     db: Session = Depends(get_db)):
    """Ask the live run to stop after its current item."""
    limiter.check(request, bucket="auto-import-stop", limit=60, window_seconds=3600)
    stopped = _request_stop()
    audit(db, actor.id, "admin.auto_import_stop", request, "stopped" if stopped else "already idle")
    db.commit()
    payload = _status_payload(db)
    payload["message"] = "درخواست توقف ثبت شد؛ اجرای فعلی تا پایان آیتم جاری می‌ایستد." if stopped \
        else "اجرایی در جریان نیست."
    return payload


class ImportFileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str | None = Field(default=None, max_length=1000)
    records: list[dict] | None = Field(default=None, max_length=IMPORT_FILE_MAX_RECORDS)
    limit: int | None = Field(default=None, ge=1, le=1000)
    dry_run: bool = False
    update: bool = False


def _resolve_import_path(raw: str) -> Path:
    """Resolve a JSON path on the server: absolute, cwd-relative or repo-relative."""
    text = str(raw or "").strip()
    if not text:
        raise ValueError("مسیر فایل خالی است.")
    given = Path(text).expanduser()
    if given.is_absolute():
        candidates = [given]
    else:
        here = Path(__file__).resolve()
        candidates = [Path.cwd() / given] + [base / given for base in here.parents[2:8]]
    found = None
    for candidate in candidates:
        try:
            if candidate.is_file():
                found = candidate.resolve()
                break
        except OSError:
            continue
    if found is None:
        raise ValueError("فایل JSON در این مسیر پیدا نشد.")
    if found.suffix.lower() != ".json":
        raise ValueError("فقط فایل JSON پذیرفته می‌شود.")
    if found.stat().st_size > IMPORT_FILE_MAX_BYTES:
        raise ValueError("حجم فایل بیشتر از ۵۰ مگابایت است.")
    return found


@router.post("/import-file")
def auto_import_import_file(data: ImportFileIn, request: Request,
                            actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Bulk import a Par30Games extraction JSON as pending draft listings."""
    limiter.check(request, bucket="auto-import-import-file", limit=10, window_seconds=3600)
    if data.path and data.records is not None:
        raise HTTPException(status_code=422,
                            detail="یکی از path یا records را بفرست، نه هر دو را.")
    if data.path:
        try:
            file_path = _resolve_import_path(data.path)
            records = par30_json_import.load_records(file_path)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        source = str(file_path)
    elif data.records is not None:
        records = list(data.records)
        source = "records"
    else:
        raise HTTPException(status_code=422,
                            detail="مسیر فایل JSON یا فهرست رکوردها لازم است.")
    if not records:
        raise HTTPException(status_code=422, detail="فایل هیچ رکوردی ندارد.")
    if len(records) > IMPORT_FILE_MAX_RECORDS:
        raise HTTPException(status_code=422,
                            detail=f"حداکثر {IMPORT_FILE_MAX_RECORDS} رکورد در هر درخواست مجاز است.")
    summary = par30_json_import.run_import(
        db, actor, records, dry_run=bool(data.dry_run), update=bool(data.update),
        limit=data.limit,
    )
    try:
        audit(db, actor.id, "admin.par30_json_import", request,
              f"{source}: total {summary['total']}, created {summary['created']}, "
              f"updated {summary['updated']}, skipped {summary['skipped']}, "
              f"failed {summary['failed']}" + (" (dry run)" if summary["dry_run"] else ""))
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
    payload = dict(summary)
    payload["source"] = source
    if summary["dry_run"]:
        payload["message"] = (
            f"بررسی خشک: {summary['created']} پیش‌نویس ساخته می‌شود، "
            f"{summary['updated']} به‌روز می‌شود، {summary['skipped']} تکراری رد می‌شود؛ چیزی ثبت نشد."
        )
    else:
        payload["message"] = (
            f"{summary['created']} پیش‌نویس ساخته شد، {summary['updated']} به‌روز شد، "
            f"{summary['skipped']} تکراری رد شد، {summary['failed']} خطا."
        )
    return payload


__all__ = ["router", "start_run"]
