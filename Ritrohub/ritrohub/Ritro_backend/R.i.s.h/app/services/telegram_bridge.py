"""Direct Bot API calls from the API server (no third-party client).

The owner's bot token lives either in the environment (``RIT_BOT_TOKEN`` /
``RIT_TELEGRAM_TOKEN``) or in the panel row ``app_settings.telegram_bot_token`` — the same
value the channel poster uses. This module resolves it, sends plain text messages
(``sendMessage``) such as a login code, and checks the ``X-Bot-Token`` header the Rust
bot sends when it calls the bot-only auth endpoints. The token never leaves the server
and never appears in an error message or log line.
"""
from __future__ import annotations

import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.core.config import settings

TOKEN_KEY = "telegram_bot_token"
PROXY_KEY = "telegram_proxy"
TOKEN_ENVS = ("RIT_BOT_TOKEN", "RIT_TELEGRAM_TOKEN")
API_BASE = "https://api.telegram.org/bot"


class TelegramSendError(Exception):
    """A sendMessage call failed; the message is safe to log or show (never holds the token)."""


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _env_token() -> str:
    for name in TOKEN_ENVS:
        value = _clean(os.environ.get(name))
        if value:
            return value
    return ""


def _setting(db, key: str) -> str:
    if db is None:
        return ""
    try:
        from app.models import AppSetting
        row = db.get(AppSetting, key)
        return _clean(row.value) if row is not None else ""
    except Exception:
        return ""


def bot_token(db=None) -> str:
    """The bot token: environment first, then the token saved in the owner panel."""
    token = _env_token()
    if token:
        return token
    return _setting(db, TOKEN_KEY)


def bot_proxy(db=None) -> str:
    proxy = _clean(os.environ.get("RIT_BOT_PROXY"))
    return proxy or _setting(db, PROXY_KEY)


def bot_username() -> str:
    return _clean(getattr(settings, "telegram_bot_username", "")) or "Ritro_peak_bot"


def telegram_url(start: str = "") -> str:
    base = f"https://t.me/{bot_username()}"
    payload = _clean(start)
    return f"{base}?start={urllib.parse.quote(payload, safe='')}" if payload else base


def _opener(proxy: str):
    if not proxy:
        return urllib.request.build_opener()
    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))


def send_text(db, chat_id, text: str, *, token: str = "", proxy: str = "",
              reply_markup: dict | None = None, disable_preview: bool = True, timeout: int = 10) -> dict:
    """Send one plain-text Telegram message; returns the result object or raises TelegramSendError."""
    token = token or bot_token(db)
    if not token:
        raise TelegramSendError("توکن ربات تلگرام روی سرور تنظیم نشده.")
    proxy = proxy or bot_proxy(db)
    params: dict[str, str] = {"chat_id": str(chat_id), "text": str(text)[:3900]}
    if disable_preview:
        params["disable_web_page_preview"] = "true"
    if reply_markup:
        params["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    url = f"{API_BASE}{token}/sendMessage"
    body = urllib.parse.urlencode(params).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with _opener(proxy).open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
        payload = json.loads(raw or "{}")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace") or "{}")
            detail = str(payload.get("description") or "")
        except Exception:
            detail = ""
        raise TelegramSendError(f"تلگرام پیام را نپذیرفت ({detail or 'HTTP ' + str(exc.code)}).")
    except Exception:
        raise TelegramSendError("اتصال به تلگرام برقرار نشد.")
    if not payload.get("ok"):
        raise TelegramSendError("تلگرام پیام را نپذیرفت.")
    return payload.get("result") or {}


def verify_bot_request(request, db) -> None:
    """Raise 503 when no token is configured, 401 when X-Bot-Token does not match it."""
    from fastapi import HTTPException
    expected = bot_token(db)
    if not expected:
        raise HTTPException(status_code=503, detail="Telegram bot is not configured on the server.")
    supplied = _clean(request.headers.get("x-bot-token") or "")
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Bot authentication failed.")
