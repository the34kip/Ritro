"""The owner's own channel posts: text, an optional picture and inline buttons (release 103).

``telegram_channel`` posts listings automatically; this module is the half that lets the
owner compose one post by hand in the panel (``/admin/owner`` → «پست دستی در کانال») and
send it to the configured channel (@Ritro_peak) through the very same bot token:

* ``normalize_text`` checks the words against Telegram's own limits (4096 for a text post,
  1024 when a photo carries them as a caption);
* ``normalize_buttons`` checks the inline keyboard — the «دکمه شیشه‌ای» the owner asked for —
  each button is one of ``url`` (http/https/tg/mailto, so a wa.me or t.me link works),
  ``callback_data`` (answered by whichever bot owns the token) or ``copy_text`` (taps copy a
  value to the clipboard); an optional ``row`` number puts buttons side by side;
* ``build_reply_markup`` writes the ``inline_keyboard`` JSON Telegram expects;
* ``send_compose`` sends the post through ``caller(method, params)`` (the same shape
  ``telegram_channel.telegram_call`` already returns): a photo post via ``sendPhoto`` with
  the caption, falling back to a text post when Telegram refuses the picture itself, and a
  text post via ``sendMessage`` otherwise.

Keeping the work here, with no database and no network of its own, is what lets
``tests/test_channel_compose_pure.py`` check every rule with the standard library alone.
Fixed Persian wording follows the site's style: no نیم‌فاصله, plain speech.
"""
from __future__ import annotations

import json
from urllib import parse as urlparse

TEXT_LIMIT = 4096
CAPTION_LIMIT = 1024
BUTTON_TEXT_LIMIT = 64
CALLBACK_LIMIT = 64
COPY_LIMIT = 256
MAX_BUTTONS = 100
MAX_PER_ROW = 8
URL_LIMIT = 1024
ALLOWED_URL_SCHEMES = {"http", "https", "tg", "mailto"}



class ComposeError(ValueError):
    """A composed post the panel can show as a plain Persian sentence."""


def normalize_text(raw, *, has_image: bool = False) -> str:
    """The post text, stripped and checked against Telegram's length limit."""
    text = str(raw if raw is not None else "").replace("\r\n", "\n").replace("\r", "\n").strip()
    limit = CAPTION_LIMIT if has_image else TEXT_LIMIT
    if len(text) > limit:
        where = "کپشن عکس" if has_image else "متن پست"
        raise ComposeError(f"{where} خیلی بلنده؛ حداکثر {limit} حرف.")
    if not text and not has_image:
        raise ComposeError("متن پست خالی است.")
    return text


def validate_url(raw) -> str:
    """A button URL: http(s), tg:// or mailto:, with a host where one is needed."""
    value = str(raw or "").strip()
    if not value:
        raise ComposeError("آدرس دکمه خالی است.")
    if len(value) > URL_LIMIT:
        raise ComposeError("آدرس دکمه خیلی بلنده.")
    if any(char.isspace() for char in value):
        raise ComposeError("آدرس دکمه نباید فاصله داشته باشد.")
    parsed = urlparse.urlsplit(value)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_URL_SCHEMES:
        raise ComposeError("آدرس دکمه باید با http:// یا https:// شروع شود.")
    if scheme in {"http", "https"} and not parsed.hostname:
        raise ComposeError("آدرس دکمه میزبان ندارد.")
    if scheme == "mailto" and "@" not in parsed.path:
        raise ComposeError("آدرس ایمیل دکمه درست نیست.")
    return value


def validate_image_url(raw) -> str:
    """The optional picture: an absolute http(s) URL Telegram can fetch itself."""
    value = str(raw or "").strip()
    if not value:
        return ""
    if len(value) > URL_LIMIT:
        raise ComposeError("آدرس تصویر خیلی بلنده.")
    if any(char.isspace() for char in value):
        raise ComposeError("آدرس تصویر نباید فاصله داشته باشد.")
    parsed = urlparse.urlsplit(value)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ComposeError("آدرس تصویر باید با https:// شروع شود و میزبان داشته باشد.")
    return value


def _clean_button(raw) -> dict:
    if not isinstance(raw, dict):
        raise ComposeError("ساختار دکمه درست نیست.")
    label = " ".join(str(raw.get("text") or "").split())
    if not label:
        raise ComposeError("هر دکمه یک عنوان می‌خواهد.")
    if len(label) > BUTTON_TEXT_LIMIT:
        raise ComposeError(f"عنوان دکمه حداکثر {BUTTON_TEXT_LIMIT} حرف می‌تواند باشد.")
    url = str(raw.get("url") or "").strip()
    callback = str(raw.get("callback_data") or "").strip()
    copy_value = str(raw.get("copy_text") or "").strip()
    chosen = [name for name, value in (("url", url), ("callback_data", callback),
                                       ("copy_text", copy_value)) if value]
    if len(chosen) != 1:
        raise ComposeError("هر دکمه فقط یک کار می‌تواند داشته باشد: آدرس، callback یا کپی متن.")
    if url:
        return {"text": label, "url": validate_url(url)}
    if callback:
        if len(callback.encode("utf-8")) > CALLBACK_LIMIT:
            raise ComposeError(f"callback دکمه حداکثر {CALLBACK_LIMIT} بایت می‌تواند باشد.")
        return {"text": label, "callback_data": callback}
    if len(copy_value) > COPY_LIMIT:
        raise ComposeError(f"متن کپی‌شونده حداکثر {COPY_LIMIT} حرف می‌تواند باشد.")
    return {"text": label, "copy_text": {"text": copy_value}}


def normalize_buttons(raw) -> list[list[dict]]:
    """Buttons as Telegram inline keyboard rows.

    Accepts a flat list of button dicts; ``row`` (an int) puts buttons with the same number
    side by side. A button without ``row`` gets a row of its own. Returns
    ``[[telegram_button, …], …]`` — empty when there are no buttons.
    """
    if not raw:
        return []
    if not isinstance(raw, (list, tuple)):
        raise ComposeError("فهرست دکمه‌ها باید لیست باشد.")
    if len(raw) > MAX_BUTTONS:
        raise ComposeError(f"تعداد دکمه‌ها حداکثر {MAX_BUTTONS} تا می‌تواند باشد.")
    rows: dict = {}
    order: list = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ComposeError("ساختار دکمه درست نیست.")
        key_raw = item.get("row")
        if key_raw is None or isinstance(key_raw, bool):
            key = ("solo", index)
        else:
            try:
                key = ("row", int(key_raw))
            except (TypeError, ValueError):
                raise ComposeError("شماره ردیف دکمه باید عدد باشد.") from None
        if key not in rows:
            rows[key] = []
            order.append(key)
        if len(rows[key]) >= MAX_PER_ROW:
            raise ComposeError(f"در هر ردیف حداکثر {MAX_PER_ROW} دکمه جا می‌شود.")
        rows[key].append(_clean_button(item))
    return [rows[key] for key in order if rows[key]]


def build_reply_markup(rows) -> str:
    """The ``reply_markup`` JSON for the inline keyboard, empty string when there is none."""
    clean = [list(row) for row in (rows or []) if row]
    if not clean:
        return ""
    return json.dumps({"inline_keyboard": clean}, ensure_ascii=False)


def preview_payload(*, text, image_url="", buttons=None) -> dict:
    """What the panel's preview shows, after the same checks the send runs."""
    image = validate_image_url(image_url)
    clean_text = normalize_text(text, has_image=bool(image))
    rows = normalize_buttons(buttons)
    return {"text": clean_text, "image_url": image, "buttons": rows}


def keyboard_buttons(rows) -> list[dict]:
    """The flat button list as stored in the history (row number kept for editing)."""
    out: list[dict] = []
    for row_index, row in enumerate(rows or []):
        for button in row or []:
            item = {"text": button.get("text", ""), "row": row_index}
            if button.get("url"):
                item["url"] = button["url"]
            elif button.get("callback_data"):
                item["callback_data"] = button["callback_data"]
            elif isinstance(button.get("copy_text"), dict):
                item["copy_text"] = button["copy_text"].get("text", "")
            out.append(item)
    return out


def _is_photo_failure(error) -> bool:
    text = str(error or "").lower()
    needles = ("photo", "image", "web page", "http url", "wrong file identifier",
               "wrong type", "file reference", "failed to get")
    return any(needle in text for needle in needles)


def send_compose(*, text: str, image: str = "", rows=None, channel: str, caller) -> dict:
    """Send one composed post through ``caller(method, params)``.

    Returns ``{"ok", "error", "message_id"}``. With an image the post is ``sendPhoto`` and
    the text is its caption; when Telegram refuses the picture itself the same post goes
    out as a text message (if there is text to send), the same rule the automatic listing
    poster follows.
    """
    markup = build_reply_markup(rows)
    base = {"chat_id": channel}
    if markup:
        base["reply_markup"] = markup
    last_error = ""
    if image:
        params = dict(base, photo=image, caption=text)
        result = caller("sendPhoto", params)
        if isinstance(result, dict) and result.get("ok"):
            message_id = (result.get("result") or {}).get("message_id") if isinstance(result.get("result"), dict) else None
            return {"ok": True, "error": "", "message_id": message_id}
        last_error = str((result or {}).get("error") or "") if isinstance(result, dict) else ""
        if not _is_photo_failure(last_error) or not text:
            return {"ok": False, "error": last_error or "ارسال به تلگرام ناموفق بود.",
                    "message_id": None}
    params = dict(base, text=text)
    result = caller("sendMessage", params)
    if isinstance(result, dict) and result.get("ok"):
        body = result.get("result")
        message_id = body.get("message_id") if isinstance(body, dict) else None
        return {"ok": True, "error": "", "message_id": message_id}
    error = str((result or {}).get("error") or last_error or "ارسال به تلگرام ناموفق بود.") \
        if isinstance(result, dict) else "ارسال به تلگرام ناموفق بود."
    return {"ok": False, "error": error, "message_id": None}
