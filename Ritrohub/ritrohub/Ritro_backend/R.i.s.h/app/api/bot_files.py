"""Admin API for the ریت bot's file table (release 74).

``bot_localizations`` keeps the فارسی‌ساز files the bot hands out inside Telegram: the game
name and its aliases (so a group question «کسی فارسی‌ساز X رو داره؟» matches), the Telegram
document ``file_id`` the bot already holds, an optional caption and a link back to the chat
or post the file came from. Nothing is uploaded here and nothing is stored in the database
but this row: the bot sends the file by its ``file_id`` into any group or private chat.

Routes (staff with ``publish_listings``, audited like every other panel write):

* ``GET    /api/admin/bot-files`` — every row, newest first, with the enabled state;
* ``POST   /api/admin/bot-files`` — add an entry;
* ``PATCH  /api/admin/bot-files/{row_id}`` — edit, enable or disable one;
* ``DELETE /api/admin/bot-files/{row_id}`` — remove one.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import BotLocalization, User
from app.services.accounts import audit
from app.services.roles import has_capability

router = APIRouter(prefix="/api/admin/bot-files", tags=["admin bot files"])

MESSAGE_NO_CAPABILITY = "این بخش برای حساب تو خاموشه؛ از مالک بخواه از «فضای مالک» روشنش کنه."
MESSAGE_NOT_FOUND = "این ردیف پیدا نشد."
MAX_ALIASES = 20


def _require(actor: User, db: Session) -> None:
    if not has_capability(actor, "publish_listings", db):
        raise HTTPException(status_code=403, detail=MESSAGE_NO_CAPABILITY)


def _clean_aliases(values) -> list[str]:
    out: list[str] = []
    for raw in values or []:
        value = " ".join(str(raw or "").split())[:80]
        if value and value.lower() not in {item.lower() for item in out}:
            out.append(value)
        if len(out) >= MAX_ALIASES:
            break
    return out


def _payload(row: BotLocalization) -> dict:
    return {
        "id": row.id,
        "game": row.game or "",
        "title": row.title or "",
        "aliases": list(row.aliases or []),
        "file_id": row.file_id or "",
        "caption": row.caption or "",
        "source_url": row.source_url or "",
        "enabled": bool(row.enabled),
        "added_at": row.added_at.isoformat() if row.added_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


class BotFileIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    game: str = Field(min_length=2, max_length=120)
    title: str = Field(default="", max_length=160)
    aliases: list[str] = Field(default_factory=list, max_length=MAX_ALIASES)
    file_id: str = Field(min_length=4, max_length=512)
    caption: str = Field(default="", max_length=1000)
    source_url: str = Field(default="", max_length=1024)
    enabled: bool = True


class BotFilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    game: str | None = Field(default=None, min_length=2, max_length=120)
    title: str | None = Field(default=None, max_length=160)
    aliases: list[str] | None = Field(default=None, max_length=MAX_ALIASES)
    file_id: str | None = Field(default=None, min_length=4, max_length=512)
    caption: str | None = Field(default=None, max_length=1000)
    source_url: str | None = Field(default=None, max_length=1024)
    enabled: bool | None = None


@router.get("")
def list_bot_files(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(user, db)
    rows = db.query(BotLocalization).order_by(BotLocalization.id.desc()).limit(1000).all()
    return {"items": [_payload(row) for row in rows], "total": len(rows)}


@router.post("", status_code=201)
def create_bot_file(data: BotFileIn, request: Request, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _require(user, db)
    row = BotLocalization(
        game=data.game.strip(),
        title=(data.title or data.game).strip()[:160],
        aliases=_clean_aliases(data.aliases),
        file_id=data.file_id.strip(),
        caption=data.caption.strip(),
        source_url=data.source_url.strip(),
        enabled=bool(data.enabled),
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    audit(db, user.id, "bot_file.created", request, f"bot localizations {row.id} ({row.game})")
    db.commit()
    db.refresh(row)
    return {"ok": True, "item": _payload(row)}


@router.patch("/{row_id}")
def update_bot_file(row_id: int, data: BotFilePatch, request: Request,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    _require(user, db)
    row = db.get(BotLocalization, row_id)
    if not row:
        raise HTTPException(status_code=404, detail=MESSAGE_NOT_FOUND)
    sent = data.model_fields_set
    if "game" in sent and data.game is not None:
        row.game = data.game.strip()
    if "title" in sent and data.title is not None:
        row.title = data.title.strip()[:160]
    if "aliases" in sent and data.aliases is not None:
        row.aliases = _clean_aliases(data.aliases)
    if "file_id" in sent and data.file_id is not None:
        row.file_id = data.file_id.strip()
    if "caption" in sent and data.caption is not None:
        row.caption = data.caption.strip()
    if "source_url" in sent and data.source_url is not None:
        row.source_url = data.source_url.strip()
    if "enabled" in sent and data.enabled is not None:
        row.enabled = bool(data.enabled)
    audit(db, user.id, "bot_file.updated", request, f"bot localizations {row.id} ({row.game})")
    db.commit()
    db.refresh(row)
    return {"ok": True, "item": _payload(row)}


@router.delete("/{row_id}")
def delete_bot_file(row_id: int, request: Request, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _require(user, db)
    row = db.get(BotLocalization, row_id)
    if not row:
        raise HTTPException(status_code=404, detail=MESSAGE_NOT_FOUND)
    label = f"{row.id} ({row.game})"
    db.delete(row)
    audit(db, user.id, "bot_file.deleted", request, f"bot localizations {label}")
    db.commit()
    return {"ok": True}
