"""The API the ریت bot uses on a foreign server to sync with this site (release 103).

One route: ``POST /api/bot/sync``. It is not a user route and takes no cookie: the caller
presents the sync key the owner generated in the panel (``/admin/owner`` → «همگام‌سازی
ربات») as ``Authorization: Bearer <key>`` or ``X-Ritro-Sync-Key: <key>``. The key is kept
only as a sha256 digest in ``app_settings``; a missing or wrong key is a plain 401 and is
never echoed back.

Request JSON (every field optional):

    {
      "bot": "rit",
      "since": 0,
      "archive": [
        {"id": 129, "url": "https://t.me/Archatech_farsisaz/129",
         "text": "…", "file": true, "channel": "Archatech_farsisaz"}
      ],
      "library": [
        {"file_id": "BQAC…", "file_name": "GTA-V-fa.zip", "caption": "…",
         "names": ["GTA V"], "chat_id": -100…, "message_id": 12,
         "kind": "application/zip", "added_at": 1700000000}
      ]
    }

Response JSON:

    {
      "ok": true,
      "server_time": 1766…,
      "archive": {"version": 1, "updated_at": 1766…, "channels": {name: {"posts": […]}}},
      "library": {"updated_at": 1766…, "items": […]},
      "listings": [{"id": 1, "title": "…", "tags": […], "game": "…", "size": "…",
                     "url": "https://ritrohub.ir/…"}],
      "stats": {"archive_in": 0, "archive_out": 42, "library_in": 0, "library_out": 3,
                 "listings": 12}
    }

The bot's side (``app.services.rit_bot.sync_with_site``) sends the same shape and applies
this answer to its own index, library and listings cache.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.rate_limit import limiter
from app.db.session import get_db
from app.services import bot_sync as sync_service

router = APIRouter(prefix="/api/bot", tags=["bot sync"])

BAD_KEY_MESSAGE = "کلید همگام‌سازی درست نیست."
MAX_PUSH_POSTS = 5000
MAX_PUSH_LIBRARY = 2000


class BotSyncIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    bot: str = Field(default="rit", max_length=40)
    since: float = Field(default=0.0, ge=0)
    archive: list[dict[str, Any]] | None = Field(default=None, max_length=MAX_PUSH_POSTS)
    library: list[dict[str, Any]] | None = Field(default=None, max_length=MAX_PUSH_LIBRARY)


def _presented_key(request: Request) -> str:
    header = (request.headers.get("authorization") or "").strip()
    if header:
        scheme, _, value = header.partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            raise HTTPException(status_code=401, detail=BAD_KEY_MESSAGE)
        return value.strip()
    return (request.headers.get("x-ritro-sync-key") or "").strip()


@router.post("/sync")
def bot_sync(data: BotSyncIn, request: Request, db: Session = Depends(get_db)):
    """One sync round-trip: push archive/library, pull the site's archive/listings/library."""
    limiter.check(request, bucket="bot-sync", limit=120, window_seconds=60)
    key = _presented_key(request)
    if not sync_service.verify(db, key):
        raise HTTPException(status_code=401, detail=BAD_KEY_MESSAGE)
    payload = {
        "bot": data.bot,
        "since": data.since,
        "archive": data.archive,
        "library": data.library,
    }
    remote = request.client.host if request.client else ""
    result = sync_service.handle_sync(db, payload, remote=remote)
    db.commit()
    return result
