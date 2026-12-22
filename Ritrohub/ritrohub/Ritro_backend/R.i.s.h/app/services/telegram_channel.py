"""Automatic Telegram channel posts for published listings (R1-final3).

The owner asked for the site itself to put each published listing into his Telegram channel,
with the bot token and an optional proxy entered in his own panel. This module is the whole
mechanism:

* settings live in ``app_settings`` (``telegram_enabled``, ``telegram_bot_token``,
  ``telegram_channel``, ``telegram_proxy``, ``telegram_template``). The token is write-only
  over the API: only ``has_token`` goes out, and no log line or error message ever carries
  it (``_safe`` strips it before anything is stored or returned);
* ``post_listing(db, listing)`` queues a listing post, idempotent per listing + content
  revision (a content hash), and ``enqueue_patch(db, listing, patch)`` queues a new patch
  entry of an approved listing;
* ``flush_outbox(db, limit=5)`` sends due rows through the Bot API using pure stdlib
  ``urllib`` (``sendPhoto`` with the cover when there is one, otherwise ``sendMessage`` with
  the web preview off), retrying with backoff 1m, 5m, 30m, 2h and marking the row
  ``failed`` after five attempts;
* ``test_connection`` runs ``getMe`` and ``getChat`` and returns the channel title or the
  exact error; ``post_test`` posts the newest approved listing right now.

No third-party HTTP library is used; an http/https proxy is applied with
``urllib.request.ProxyHandler``. A socks URL is refused with a plain message: it would need
the ``socks`` extra, which this build does not include.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from sqlalchemy.orm import Session

from app.core.config import settings as app_settings
from app.models import AppSetting, DownloadListing, ListingPatch, TelegramOutbox
from app.services import urls as site_urls
from app.services.channel_caption import (
    BUTTON_TEXT,
    CAPTION_LIMIT,
    KIND_LABELS_FA,
    build_caption_text,
    build_patch_caption_text,
    kind_label as _kind_label_of,
    send_post,
)
from app.services import channel_compose

log = logging.getLogger("ritro.telegram")

KEY_ENABLED = "telegram_enabled"
KEY_TOKEN = "telegram_bot_token"
KEY_CHANNEL = "telegram_channel"
KEY_PROXY = "telegram_proxy"
KEY_TEMPLATE = "telegram_template"

ALL_KEYS = (KEY_ENABLED, KEY_TOKEN, KEY_CHANNEL, KEY_PROXY, KEY_TEMPLATE)

MAX_ATTEMPTS = 5
BACKOFF_SECONDS = (60, 300, 1800, 7200)      # 1m, 5m, 30m, 2h after attempts 1..4
DEFAULT_LIMIT = 5
API_BASE = "https://api.telegram.org/bot"

CHANNEL_RE = re.compile(r"^(-?\d{5,}|@[A-Za-z][A-Za-z0-9_]{3,31})$")
TOKEN_RE = re.compile(r"^[0-9]{3,20}:[A-Za-z0-9_-]{20,}$")
SOCKS_RE = re.compile(r"^socks[45h]?://", re.IGNORECASE)
PROXY_RE = re.compile(r"^https?://[^\s/]+", re.IGNORECASE)

SOCKS_ERROR_FA = ("پروکسی SOCKS نیاز به بستهٔ socks (PySocks) دارد و در این نصب فعال نیست؛ "
                  "پروکسی http یا https بگذار.")


class TelegramConfigError(ValueError):
    """A setting the owner typed is not usable; the message is shown in the panel."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _safe(text: object, token: str = "") -> str:
    """Strip the bot token out of any error text before storing or returning it."""
    out = str(text or "")
    if token:
        out = out.replace(token, "***")
        # The token also appears URL-encoded inside some exception strings.
        out = out.replace(urlparse.quote(token, safe=""), "***")
    return out[:2000]


# --- settings ---------------------------------------------------------------------------

def _rows(db: Session) -> dict[str, AppSetting]:
    return {row.key: row for row in db.query(AppSetting).filter(AppSetting.key.in_(ALL_KEYS)).all()}


def get_config(db: Session) -> dict:
    """The full config, token included. Backend-only: never return this dict from an API."""
    rows = _rows(db)
    def value(key: str) -> str:
        row = rows.get(key)
        return (row.value if row is not None and row.value is not None else "")
    return {
        "enabled": value(KEY_ENABLED).strip().lower() in {"1", "true", "yes", "on"},
        "token": value(KEY_TOKEN).strip(),
        "channel": value(KEY_CHANNEL).strip(),
        "proxy": value(KEY_PROXY).strip(),
        "template": value(KEY_TEMPLATE),
    }


def public_config(db: Session, outbox_limit: int = 10) -> dict:
    """What the owner panel sees. The token itself never leaves the server."""
    cfg = get_config(db)
    rows = (db.query(TelegramOutbox).order_by(TelegramOutbox.id.desc())
            .limit(max(1, min(int(outbox_limit or 10), 50))).all())
    return {
        "enabled": cfg["enabled"],
        "has_token": bool(cfg["token"]),
        "channel": cfg["channel"],
        "proxy": cfg["proxy"],
        "template": cfg["template"],
        "outbox": [outbox_payload(row) for row in rows],
    }


def outbox_payload(row: TelegramOutbox) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "kind": row.kind,
        "ref_id": row.ref_id,
        "payload": (row.payload or "")[:500],
        "status": row.status,
        "attempts": int(row.attempts or 0),
        "last_error": row.last_error or "",
        "next_attempt_at": row.next_attempt_at.isoformat() if row.next_attempt_at else None,
        "sent_at": row.sent_at.isoformat() if row.sent_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def validate_inputs(*, channel: str | None = None, token: str | None = None,
                    proxy: str | None = None, template: str | None = None) -> dict:
    """Normalize and check the values the panel sends. Raises TelegramConfigError."""
    clean: dict = {}
    if channel is not None:
        text = channel.strip()
        if text and not text.startswith("@") and not text.startswith("-") and text.isdigit():
            text = "-" + text
        if text and not CHANNEL_RE.match(text):
            raise TelegramConfigError("نام کانال باید مانند @ritro_peak یا شناسهٔ عددی -100… باشد.")
        clean[KEY_CHANNEL] = text[:120]
    if token is not None:
        text = token.strip()
        if text and not TOKEN_RE.match(text):
            raise TelegramConfigError("توکن ربات تلگرام شکل درستی ندارد (مثل ۱۲۳۴۵۶:ABC…).")
        if text:
            clean[KEY_TOKEN] = text
    if proxy is not None:
        text = proxy.strip()
        if text:
            if SOCKS_RE.match(text):
                raise TelegramConfigError(SOCKS_ERROR_FA)
            parsed = urlparse.urlsplit(text)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
                raise TelegramConfigError("آدرس پروکسی باید با http:// یا https:// شروع شود.")
        clean[KEY_PROXY] = text[:500]
    if template is not None:
        clean[KEY_TEMPLATE] = template.strip()[:1000]
    return clean


def save_config(db: Session, clean: dict, *, enabled: bool | None = None,
                updated_by: int | None = None) -> list[str]:
    """Write the cleaned keys; returns the names of the fields that changed."""
    changed: list[str] = []
    rows = _rows(db)
    now = _now()
    def put(key: str, value: str):
        row = rows.get(key)
        if row is None:
            row = AppSetting(key=key, value=value, updated_by=updated_by, updated_at=now)
            db.add(row)
            rows[key] = row
        elif (row.value or "") != value:
            row.value = value
            row.updated_by = updated_by
            row.updated_at = now
        changed.append(key)
    if enabled is not None:
        put(KEY_ENABLED, "1" if enabled else "0")
    for key, value in clean.items():
        put(key, value)
    return changed


# --- caption and payload ----------------------------------------------------------------

def _base_url() -> str:
    return (app_settings.public_base_url or "https://ritrohub.ir").rstrip("/")


def absolute_url(value: str) -> str:
    """A site path (/assets/…, /data/…) as an absolute URL; a full URL stays as it is."""
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("http://") or text.startswith("https://"):
        return text
    return _base_url() + (text if text.startswith("/") else "/" + text)


def listing_url(listing: DownloadListing) -> str:
    return _base_url() + site_urls.listing_path(listing)


def cover_url(listing: DownloadListing) -> str:
    """The listing's cover as an absolute URL, empty when it has none."""
    images = list(listing.images or [])
    first = next((str(item).strip() for item in images if str(item or "").strip()), "")
    if not first:
        return ""
    url = absolute_url(first)
    return url if url.startswith(("http://", "https://")) else ""


def kind_label(listing: DownloadListing) -> str:
    return _kind_label_of(getattr(listing, "kind", ""))


def build_caption(listing: DownloadListing, template: str | None = None) -> str:
    """The caption text for a listing post, trimmed to Telegram's 1024 characters."""
    return build_caption_text(listing, listing_url(listing), template)


def build_patch_caption(listing: DownloadListing, patch: ListingPatch) -> str:
    """The caption text for a new patch entry of an approved listing."""
    return build_patch_caption_text(listing, patch, listing_url(listing))


def content_hash(*, kind: str, listing_id: int, ref_id: int | None, caption: str,
                 cover: str, url: str) -> str:
    raw = json.dumps([kind, listing_id, ref_id, caption, cover, url], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# --- outbox enqueue ---------------------------------------------------------------------

def _existing(db: Session, *, listing_id: int, kind: str, ref_id: int | None,
              digest: str) -> TelegramOutbox | None:
    query = db.query(TelegramOutbox).filter(
        TelegramOutbox.listing_id == listing_id,
        TelegramOutbox.kind == kind,
        TelegramOutbox.content_hash == digest,
        TelegramOutbox.status.in_(["pending", "sent"]),
    )
    if ref_id is None:
        query = query.filter(TelegramOutbox.ref_id.is_(None))
    else:
        query = query.filter(TelegramOutbox.ref_id == ref_id)
    return query.first()


def post_listing(db: Session, listing: DownloadListing) -> TelegramOutbox | None:
    """Queue one post for an approved listing; idempotent per listing + content revision.

    Returns the new row, or the existing pending/sent row for the same content, or None
    when the listing is not approved (or the channel feature is switched off).
    """
    if listing is None or listing.status != "approved":
        return None
    cfg = get_config(db)
    if not cfg["enabled"]:
        return None
    caption = build_caption(listing, cfg["template"])
    cover = cover_url(listing)
    url = listing_url(listing)
    digest = content_hash(kind="listing", listing_id=listing.id, ref_id=None,
                          caption=caption, cover=cover, url=url)
    existing = _existing(db, listing_id=listing.id, kind="listing", ref_id=None, digest=digest)
    if existing is not None:
        return existing
    row = TelegramOutbox(listing_id=listing.id, kind="listing", ref_id=None, payload=caption,
                         content_hash=digest, status="pending", attempts=0, last_error="",
                         next_attempt_at=_now(), created_at=_now())
    db.add(row)
    db.flush()
    return row


def enqueue_patch(db: Session, listing: DownloadListing, patch: ListingPatch) -> TelegramOutbox | None:
    """Queue a post for a new patch entry when the listing is already approved."""
    if listing is None or patch is None or listing.status != "approved":
        return None
    cfg = get_config(db)
    if not cfg["enabled"]:
        return None
    caption = build_patch_caption(listing, patch)
    cover = cover_url(listing)
    url = listing_url(listing)
    digest = content_hash(kind="patch", listing_id=listing.id, ref_id=patch.id,
                          caption=caption, cover=cover, url=url)
    existing = _existing(db, listing_id=listing.id, kind="patch", ref_id=patch.id, digest=digest)
    if existing is not None:
        return existing
    row = TelegramOutbox(listing_id=listing.id, kind="patch", ref_id=patch.id, payload=caption,
                         content_hash=digest, status="pending", attempts=0, last_error="",
                         next_attempt_at=_now(), created_at=_now())
    db.add(row)
    db.flush()
    return row


# --- Bot API (pure stdlib urllib) -------------------------------------------------------

def _opener(proxy: str = ""):
    proxy = (proxy or "").strip()
    if not proxy:
        return urlrequest.build_opener()
    if SOCKS_RE.match(proxy):
        raise TelegramConfigError(SOCKS_ERROR_FA)
    parsed = urlparse.urlsplit(proxy)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise TelegramConfigError("آدرس پروکسی باید با http:// یا https:// شروع شود.")
    return urlrequest.build_opener(
        urlrequest.ProxyHandler({"http": proxy, "https": proxy}))


def telegram_call(method: str, params: dict, *, token: str, proxy: str = "",
                  timeout: int = 15) -> dict:
    """Call one Bot API method. Returns {ok, result, error}; never raises for API errors."""
    if not token:
        return {"ok": False, "result": None, "error": "توکن ربات ثبت نشده."}
    url = f"{API_BASE}{token}/{method}"
    data = urlparse.urlencode({k: ("" if v is None else str(v)) for k, v in params.items()}).encode("utf-8")
    request = urlrequest.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        opener = _opener(proxy)
        with opener.open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except TelegramConfigError as exc:
        return {"ok": False, "result": None, "error": str(exc)}
    except urlerror.HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read().decode("utf-8", errors="replace"))
            detail = body.get("description") or ""
        except Exception:
            detail = ""
        return {"ok": False, "result": None,
                "error": _safe(detail or f"HTTP {exc.code}", token)}
    except (urlerror.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return {"ok": False, "result": None,
                "error": _safe(f"اتصال به تلگرام برقرار نشد: {reason}", token)}
    try:
        body = json.loads(raw)
    except ValueError:
        return {"ok": False, "result": None, "error": "پاسخ تلگرام خوانده نشد."}
    if not body.get("ok"):
        return {"ok": False, "result": None,
                "error": _safe(body.get("description") or "تلگرام درخواست را رد کرد.", token)}
    return {"ok": True, "result": body.get("result"), "error": ""}


def _config_caller(cfg: dict):
    def caller(method: str, params: dict) -> dict:
        return telegram_call(method, params, token=cfg["token"], proxy=cfg["proxy"])
    return caller


# --- flushing and retries ---------------------------------------------------------------

def flush_outbox(db: Session, *, limit: int = DEFAULT_LIMIT, caller=None,
                 now: datetime | None = None, dry_run: bool = False) -> dict:
    """Send due pending rows (at most ``limit``). Caller commits.

    ``caller`` defaults to the real Bot API from the stored settings; tests pass a fake.
    Retries: after attempts 1..4 the row waits 1m, 5m, 30m, 2h; after the fifth failure it
    becomes ``failed`` and stays visible in the panel.
    """
    now = _aware(now) or _now()
    cfg = get_config(db)
    cap = max(1, int(limit or DEFAULT_LIMIT))
    pending = (db.query(TelegramOutbox)
               .filter(TelegramOutbox.status == "pending")
               .order_by(TelegramOutbox.id.asc()).all())
    due = []
    for row in pending:
        when = _aware(row.next_attempt_at)
        if when is None or when <= now:
            due.append(row)
        if len(due) >= cap:
            break
    if dry_run:
        items = []
        for row in due:
            listing = db.get(DownloadListing, row.listing_id)
            items.append({
                "id": row.id, "listing_id": row.listing_id, "kind": row.kind,
                "status": row.status, "attempts": row.attempts,
                "payload": row.payload,
                "url": listing_url(listing) if listing else "",
                "cover": cover_url(listing) if listing else "",
            })
        return {"dry_run": True, "due": len(items), "items": items}

    if not cfg["enabled"]:
        return {"skipped": "disabled", "due": len(due), "sent": 0, "failed": 0, "retried": 0}
    if not cfg["token"] or not cfg["channel"]:
        return {"skipped": "incomplete", "due": len(due), "sent": 0, "failed": 0, "retried": 0}

    if caller is None:
        caller = _config_caller(cfg)
    sent = failed = retried = 0
    results = []
    for row in due:
        listing = db.get(DownloadListing, row.listing_id)
        if listing is None:
            row.status = "failed"
            row.last_error = "مطلب حذف شده است."
            failed += 1
            results.append({"id": row.id, "ok": False, "error": row.last_error})
            continue
        caption = row.payload or build_caption(listing, cfg["template"])
        outcome = send_post(caption, listing_url(listing), cover_url(listing),
                            cfg["channel"], caller=caller)
        row.attempts = int(row.attempts or 0) + 1
        if outcome["ok"]:
            row.status = "sent"
            row.sent_at = now
            row.next_attempt_at = None
            row.last_error = ""
            sent += 1
            results.append({"id": row.id, "ok": True, "error": ""})
            continue
        row.last_error = _safe(outcome["error"], cfg["token"])
        if row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
            row.next_attempt_at = None
            failed += 1
        else:
            delay = BACKOFF_SECONDS[min(row.attempts - 1, len(BACKOFF_SECONDS) - 1)]
            row.next_attempt_at = now + timedelta(seconds=delay)
            retried += 1
        results.append({"id": row.id, "ok": False, "error": row.last_error,
                        "attempts": row.attempts, "status": row.status})
    db.flush()
    return {"due": len(due), "sent": sent, "failed": failed, "retried": retried,
            "items": results}


def flush_outbox_background(limit: int = DEFAULT_LIMIT) -> dict:
    """Opportunistic worker called as a lightweight background task after admin actions.

    Opens its own session and swallows every error, so the request that scheduled it is
    never slowed or broken by Telegram being unreachable.
    """
    from app.db.session import SessionLocal
    try:
        with SessionLocal() as db:
            report = flush_outbox(db, limit=limit)
            db.commit()
            return report
    except Exception:
        log.exception("telegram outbox flush failed")
        return {"error": "flush_failed"}


# --- owner actions ----------------------------------------------------------------------

def test_connection(db: Session) -> dict:
    """Run getMe and getChat; returns the channel title or the exact error."""
    cfg = get_config(db)
    if not cfg["token"]:
        return {"ok": False, "error": "اول توکن ربات را ذخیره کن."}
    if not cfg["channel"]:
        return {"ok": False, "error": "نام کانال را وارد و ذخیره کن."}
    me = telegram_call("getMe", {}, token=cfg["token"], proxy=cfg["proxy"])
    if not me["ok"]:
        return {"ok": False, "error": f"getMe: {me['error']}"}
    bot = me.get("result") or {}
    chat = telegram_call("getChat", {"chat_id": cfg["channel"]}, token=cfg["token"],
                         proxy=cfg["proxy"])
    if not chat["ok"]:
        return {"ok": False, "bot_username": bot.get("username") or "",
                "error": f"getChat: {chat['error']}"}
    info = chat.get("result") or {}
    return {
        "ok": True,
        "bot_username": bot.get("username") or "",
        "channel_title": info.get("title") or "",
        "channel_username": info.get("username") or "",
        "channel_id": info.get("id"),
        "error": "",
    }


def post_test(db: Session, *, caller=None) -> dict:
    """Post the newest approved listing right now, even if the toggle is off."""
    cfg = get_config(db)
    if not cfg["token"]:
        return {"ok": False, "error": "اول توکن ربات را ذخیره کن."}
    if not cfg["channel"]:
        return {"ok": False, "error": "نام کانال را وارد و ذخیره کن."}
    listing = (db.query(DownloadListing)
               .filter(DownloadListing.status == "approved")
               .order_by(DownloadListing.published_at.desc().nullslast(),
                         DownloadListing.id.desc()).first())
    if listing is None:
        return {"ok": False, "error": "هنوز مطلب منتشرشده‌ای نیست که تست شود."}
    caption = build_caption(listing, cfg["template"])
    cover = cover_url(listing)
    url = listing_url(listing)
    if caller is None:
        caller = _config_caller(cfg)
    outcome = send_post(caption, url, cover, cfg["channel"], caller=caller)
    now = _now()
    row = TelegramOutbox(listing_id=listing.id, kind="listing", ref_id=None, payload=caption,
                         content_hash="test:" + content_hash(kind="listing", listing_id=listing.id,
                                                             ref_id=None, caption=caption,
                                                             cover=cover, url=url),
                         status="sent" if outcome["ok"] else "failed",
                         attempts=1, last_error=_safe(outcome["error"], cfg["token"]),
                         next_attempt_at=None, sent_at=now if outcome["ok"] else None,
                         created_at=now)
    db.add(row)
    db.flush()
    if not outcome["ok"]:
        return {"ok": False, "error": row.last_error, "listing_id": listing.id}
    return {"ok": True, "error": "", "listing_id": listing.id, "title": listing.title,
            "outbox_id": row.id}


# --- the owner's own composed post (release 103) ---------------------------------------

KEY_CUSTOM_HISTORY = "telegram_custom_history"
CUSTOM_HISTORY_LIMIT = 15
DEFAULT_POST_CHANNEL = "@Ritro_peak"


def custom_channel(db: Session) -> str:
    """Where a composed post goes: the configured channel, else @Ritro_peak."""
    cfg = get_config(db)
    return cfg["channel"] or DEFAULT_POST_CHANNEL


def custom_history(db: Session) -> list[dict]:
    """The last composed posts (newest first), safe to return from the owner API."""
    row = db.get(AppSetting, KEY_CUSTOM_HISTORY)
    if row is None or not (row.value or "").strip():
        return []
    try:
        items = json.loads(row.value)
    except ValueError:
        return []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)][:CUSTOM_HISTORY_LIMIT]


def _remember_custom_post(db: Session, entry: dict, *, updated_by: int | None = None) -> None:
    items = [entry] + custom_history(db)
    items = items[:CUSTOM_HISTORY_LIMIT]
    row = db.get(AppSetting, KEY_CUSTOM_HISTORY)
    if row is None:
        row = AppSetting(key=KEY_CUSTOM_HISTORY, value="", updated_at=_now())
        db.add(row)
    row.value = json.dumps(items, ensure_ascii=False)
    row.updated_by = updated_by
    row.updated_at = _now()
    db.flush()


def send_custom_post(db: Session, *, text: str, image_url: str = "", buttons=None,
                     caller=None, updated_by: int | None = None) -> dict:
    """Send one post the owner composed in the panel to the channel.

    Reuses the stored bot token and proxy (the same rows the automatic poster reads) and
    never queues or touches the listing outbox. Raises TelegramConfigError or
    channel_compose.ComposeError with a sentence the panel can show; otherwise returns
    ``{ok, error, message_id, channel}`` and records the attempt in the small history.
    """
    cfg = get_config(db)
    if not cfg["token"]:
        raise TelegramConfigError("اول توکن ربات را ذخیره کن.")
    channel = custom_channel(db)
    image = ""
    if str(image_url or "").strip():
        image = channel_compose.validate_image_url(absolute_url(str(image_url).strip()))
    rows = channel_compose.normalize_buttons(buttons)
    clean_text = channel_compose.normalize_text(text, has_image=bool(image))
    if caller is None:
        caller = _config_caller(cfg)
    outcome = channel_compose.send_compose(text=clean_text, image=image, rows=rows,
                                           channel=channel, caller=caller)
    error = _safe(outcome.get("error") or "", cfg["token"])
    entry = {
        "at": _now().isoformat(),
        "channel": channel,
        "text": clean_text[:1500],
        "image_url": image[:500],
        "buttons": channel_compose.keyboard_buttons(rows)[:30],
        "ok": bool(outcome.get("ok")),
        "error": error[:300],
        "message_id": outcome.get("message_id"),
    }
    _remember_custom_post(db, entry, updated_by=updated_by)
    if not outcome.get("ok"):
        return {"ok": False, "error": error or "ارسال به تلگرام ناموفق بود.",
                "message_id": None, "channel": channel}
    return {"ok": True, "error": "", "message_id": outcome.get("message_id"),
            "channel": channel}
