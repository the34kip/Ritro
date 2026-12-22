"""Owner-only settings for automatic Telegram channel posts (R1-final3).

All four routes ask ``owner_user`` on the server: an admin or content admin gets 403 no
matter what the panel draws. The bot token is write-only: GET answers ``has_token`` only,
PATCH with a blank token leaves the stored one unchanged, and the token never appears in an
audit row, a log line or an error string.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import owner_user
from app.db.session import get_db
from app.models import User
from app.services import bot_sync, channel_compose, rit_bot, telegram_channel
from app.services.accounts import audit

router = APIRouter(prefix="/api/admin/owner/telegram", tags=["owner telegram"])


class TelegramSettingsIn(BaseModel):
    enabled: bool | None = None
    channel: str | None = Field(default=None, max_length=120)
    token: str | None = Field(default=None, max_length=250)
    proxy: str | None = Field(default=None, max_length=500)
    template: str | None = Field(default=None, max_length=1000)


@router.get("")
def get_telegram_settings(_: User = Depends(owner_user), db: Session = Depends(get_db)):
    return telegram_channel.public_config(db)


@router.patch("")
def update_telegram_settings(data: TelegramSettingsIn, request: Request,
                             actor: User = Depends(owner_user), db: Session = Depends(get_db)):
    sent = data.model_fields_set
    try:
        clean = telegram_channel.validate_inputs(
            channel=data.channel if "channel" in sent else None,
            token=data.token if "token" in sent else None,
            proxy=data.proxy if "proxy" in sent else None,
            template=data.template if "template" in sent else None,
        )
    except telegram_channel.TelegramConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    # A blank token never clears the stored one (write-only field); other blank fields are
    # only written when the panel really sent them, so a PATCH cannot wipe settings.
    clean = {key: value for key, value in clean.items()
             if not (key == telegram_channel.KEY_TOKEN and not str(value or "").strip())}
    changed = telegram_channel.save_config(
        db, clean, enabled=data.enabled if "enabled" in sent else None, updated_by=actor.id)
    # Only field names go into the audit row: never the token, never proxy credentials.
    audit(db, actor.id, "owner.telegram_update", request, "fields: " + ", ".join(changed or ["—"]))
    db.commit()
    return telegram_channel.public_config(db)


@router.post("/test")
def test_telegram_connection(request: Request, actor: User = Depends(owner_user),
                             db: Session = Depends(get_db)):
    result = telegram_channel.test_connection(db)
    audit(db, actor.id, "owner.telegram_test", request,
          "ok" if result.get("ok") else "failed")
    db.commit()
    return result


@router.post("/post-test")
def test_telegram_post(request: Request, actor: User = Depends(owner_user),
                       db: Session = Depends(get_db)):
    result = telegram_channel.post_test(db)
    audit(db, actor.id, "owner.telegram_post_test", request,
          f"listing {result.get('listing_id')} ok={bool(result.get('ok'))}")
    db.commit()
    return result


@router.get("/rit-bot")
def rit_bot_status(_: User = Depends(owner_user), db: Session = Depends(get_db)):
    """The ریت poller's real state, not only whether the token answers getMe.

    Release 74: the panel showed the bot as online because the channel test reached getMe,
    while the poller never started. This answers what the poller itself is doing: alive or
    not, where the token came from (env or this panel), the last getUpdates answer, the last
    error and how many files it has handed out.
    """
    status = rit_bot.health()
    cfg = telegram_channel.get_config(db)
    status["panel_has_token"] = bool(cfg["token"])
    status["panel_proxy_set"] = bool(cfg["proxy"])
    status["channel"] = cfg["channel"]
    return status


@router.post("/rit-bot/restart")
def rit_bot_restart(request: Request, actor: User = Depends(owner_user),
                    db: Session = Depends(get_db)):
    """Start a stopped poller, or ask a live one to re-read the token and proxy."""
    result = rit_bot.restart_poller()
    audit(db, actor.id, "owner.rit_bot_restart", request, f"restarted={bool(result.get('restarted'))}")
    db.commit()
    result["status"] = rit_bot.health()
    return result


# --- the owner's own channel post (release 103) -----------------------------------------

class ComposeButtonIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=channel_compose.BUTTON_TEXT_LIMIT)
    url: str | None = Field(default=None, max_length=channel_compose.URL_LIMIT)
    callback_data: str | None = Field(default=None, max_length=channel_compose.CALLBACK_LIMIT)
    copy_text: str | None = Field(default=None, max_length=channel_compose.COPY_LIMIT)
    row: int | None = Field(default=None, ge=0, le=50)


class ComposePostIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(default="", max_length=channel_compose.TEXT_LIMIT)
    image_url: str = Field(default="", max_length=channel_compose.URL_LIMIT)
    buttons: list[ComposeButtonIn] = Field(default_factory=list, max_length=channel_compose.MAX_BUTTONS)


@router.get("/custom-posts")
def custom_posts(_: User = Depends(owner_user), db: Session = Depends(get_db)):
    """Where a composed post goes and the last few that were sent."""
    return {"channel": telegram_channel.custom_channel(db),
            "recent": telegram_channel.custom_history(db)}


@router.post("/custom-post")
def send_custom_post(data: ComposePostIn, request: Request,
                     actor: User = Depends(owner_user), db: Session = Depends(get_db)):
    """Send one composed post (text, optional image, inline buttons) to the channel now."""
    try:
        result = telegram_channel.send_custom_post(
            db, text=data.text, image_url=data.image_url,
            buttons=[button.model_dump() for button in data.buttons],
            updated_by=actor.id)
    except (telegram_channel.TelegramConfigError, channel_compose.ComposeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit(db, actor.id, "owner.telegram_custom_post", request,
          f"ok={bool(result.get('ok'))} chars={len(data.text)} "
          f"buttons={len(data.buttons)} image={bool(data.image_url)}")
    db.commit()
    return {**result, "recent": telegram_channel.custom_history(db)}


# --- the bot host's sync key (release 103) ----------------------------------------------

@router.get("/bot-sync")
def bot_sync_state(_: User = Depends(owner_user), db: Session = Depends(get_db)):
    """The sync endpoint URL, whether a key exists (its prefix only, never the key) and the last sync."""
    return bot_sync.public_state(db, telegram_channel._base_url())


@router.post("/bot-sync/key")
def bot_sync_new_key(request: Request, actor: User = Depends(owner_user),
                     db: Session = Depends(get_db)):
    """Generate a new sync key (replacing any old one); the plain key is shown once."""
    raw = bot_sync.generate_key(db, updated_by=actor.id)
    audit(db, actor.id, "owner.bot_sync_key", request, f"new sync key {raw[:8]}…")
    db.commit()
    state = bot_sync.public_state(db, telegram_channel._base_url())
    return {**state, "key": raw}
