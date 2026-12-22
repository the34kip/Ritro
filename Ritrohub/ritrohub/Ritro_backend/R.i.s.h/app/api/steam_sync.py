"""Admin API for the Steam popularity sync (release 79).

* ``POST /api/admin/steam/sync`` — admin/owner only, audited and rate-limited: starts
  the sync in a background thread (one run at a time) and returns 202;
* ``GET  /api/admin/steam/sync`` — the running state, the last stored run (time, counts,
  source errors, matches) and a short history.

The sync itself lives in ``app.services.steam_sync``; this module only starts the
thread and reads the stored ``steam_sync_runs`` rows.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.core.rate_limit import limiter
from app.db.session import SessionLocal, get_db
from app.models import SteamSyncRun, User
from app.services import steam_sync
from app.services.accounts import audit

router = APIRouter(prefix="/api/admin/steam", tags=["admin steam sync"])
log = logging.getLogger("ritro.steam_sync_api")

_LOCK = threading.Lock()
_STATE: dict = {"running": False, "run_id": "", "started_at": "", "status": ""}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _worker(actor_id: int, run_id: str) -> None:
    db = SessionLocal()
    result_public: dict | None = None
    try:
        payload = steam_sync.sync_once(db, actor_id=actor_id)
        counts = payload.get("counts") or {}
        summary = (f"ranked {counts.get('ranked', 0)}, linked {counts.get('linked_from_links', 0)}, "
                   f"matched {counts.get('matched', 0)}, proposed {counts.get('proposed', 0)}, "
                   f"sources failed {counts.get('sources_failed', 0)}")
        audit(db, actor_id, "admin.steam_sync_done", None, summary)
        db.commit()
        result_public = payload
    except Exception as exc:
        log.exception("steam sync worker failed")
        try:
            db.rollback()
        except Exception:
            pass
        try:
            now = datetime.now(timezone.utc)
            failed = SteamSyncRun(
                status="failed", actor_id=actor_id, started_at=now, finished_at=now,
                payload={"errors": [f"همگام‌سازی با استیم انجام نشد: {type(exc).__name__}"],
                         "sources": [], "counts": {}, "matched": [], "proposals": [],
                         "lists": {"most_played": [], "top_sellers": [], "new_releases": []}},
            )
            db.add(failed)
            db.commit()
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
    finally:
        try:
            db.close()
        except Exception:
            pass
        with _LOCK:
            _STATE.update({"running": False, "run_id": "", "started_at": "", "status": ""})


@router.post("/sync", status_code=202)
def start_steam_sync(request: Request, actor: User = Depends(admin_user),
                     db: Session = Depends(get_db)):
    """Start the Steam popularity sync in a background thread (one at a time)."""
    limiter.check(request, bucket="steam-sync-start", limit=6, window_seconds=3600)
    with _LOCK:
        if _STATE.get("running"):
            raise HTTPException(status_code=409,
                                detail="یک سینک استیم همین حالا در حال اجراست؛ صبر کن تموم شه.")
        run_id = uuid4().hex[:10]
        _STATE.update({"running": True, "run_id": run_id, "started_at": _now_iso(),
                       "status": "running"})
    audit(db, actor.id, "admin.steam_sync_start", request, f"run {run_id}")
    db.commit()
    thread = threading.Thread(target=_worker, args=(actor.id, run_id),
                              daemon=True, name=f"steam-sync-{run_id}")
    thread.start()
    return {
        "ok": True,
        "running": True,
        "run": {"run_id": run_id, "status": "running", "started_at": _STATE["started_at"]},
        "message": "سینک محبوب‌ها با استیم شروع شد؛ نتیجه در همین صفحه به‌روز می‌شود.",
    }


@router.get("/sync")
def steam_sync_status(actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Running state, the last stored sync run and a short history."""
    with _LOCK:
        running = bool(_STATE.get("running"))
        state = dict(_STATE)
    last_row = steam_sync.last_sync_run(db)
    history_rows = steam_sync.recent_runs(db, 10)
    last = steam_sync.run_public(last_row)
    current = {"run_id": state.get("run_id", ""), "status": "running",
               "started_at": state.get("started_at", "")} if running else last
    return {
        "running": running,
        "current": current,
        "last": last,
        "last_sync_at": (last or {}).get("finished_at") or (last or {}).get("started_at") or "",
        "history": [steam_sync.run_public(row) for row in history_rows if row is not None],
    }
