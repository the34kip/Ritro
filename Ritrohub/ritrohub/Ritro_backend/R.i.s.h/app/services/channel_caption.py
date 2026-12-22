"""The words of the owner's Telegram channel posts, kept free of the database and HTTP.

``telegram_channel`` queues a post for every published listing; this module builds the
caption text and sends one post through a caller function. Keeping the text work here means
the pure tests (``tests/test_channel_caption_pure.py``) run with the standard library alone,
without SQLAlchemy or a database.

The default post is a clean, readable block in the site's own Persian wording, without
نیم‌فاصله:

    «عنوان مطلب»
    فارسی ساز · نسخه 1.2
    برچسب ها: Action، Shooter
    حجم: ۲۴ مگابایت · ZIP

    خلاصه کوتاه مطلب

    https://ritrohub.ir/...

Every part is optional: a listing with no version, tags, size or summary simply has fewer
lines, and a listing with no cover goes out as a text post. The link to the site page is
never cut: when a caption is longer than Telegram's 1024 characters the summary is shortened
first, then the head lines.
"""
from __future__ import annotations

import json
import re

CAPTION_LIMIT = 1024
SUMMARY_LIMIT = 220
PATCH_BODY_LIMIT = 500
BUTTON_TEXT = "باز کردن در ریترو"

# No نیم‌فاصله in the fixed words: the site's wording, typed plainly.
KIND_LABELS_FA = {
    "mod": "مود",
    "game": "بازی",
    "localization": "فارسی ساز",
    "featured": "ویژه",
    "tool": "ابزار",
}

_WHITESPACE = re.compile(r"\s+")
# A photo Telegram refused to fetch is a cover problem, not a chat/permission problem: the
# same post still goes out as text instead of retrying the broken picture for two hours.
_PHOTO_ERROR = re.compile(
    r"photo|image|web page|http url|wrong file identifier|wrong type|file reference|"
    r"failed to get",
    re.IGNORECASE,
)


def _one_line(text) -> str:
    return _WHITESPACE.sub(" ", str(text or "")).strip()


def kind_label(kind) -> str:
    value = str(kind or "").strip().lower()
    return KIND_LABELS_FA.get(value, str(kind or "").strip())


def _version_of(listing) -> str:
    return _one_line(getattr(listing, "version", "") or getattr(listing, "latest_version", ""))


def _tags_of(listing) -> list[str]:
    tags = []
    for raw in (getattr(listing, "tags", None) or []):
        value = _one_line(raw).strip("#").strip()
        if value and value not in tags:
            tags.append(value)
    return tags


def _size_of(listing) -> list[str]:
    parts: list[str] = []
    fmt = _one_line(getattr(listing, "file_format", "") or "")
    label = _one_line(getattr(listing, "file_size_label", "") or "")
    if fmt:
        parts.append(fmt.upper() if len(fmt) <= 5 else fmt)
    if label:
        parts.append(label)
    return parts


def _summary_of(listing) -> str:
    summary = _one_line(getattr(listing, "summary", "") or "")
    if not summary:
        summary = _one_line(getattr(listing, "description", "") or "")
    if len(summary) > SUMMARY_LIMIT:
        summary = summary[: SUMMARY_LIMIT - 1].rstrip() + "…"
    return summary


def _title_of(listing) -> str:
    return _one_line(getattr(listing, "title", "") or "") or "بدون عنوان"


def listing_values(listing, url: str) -> dict:
    """Every field a custom channel template may use."""
    tags = _tags_of(listing)
    joined_tags = "، ".join(tags)
    summary = _one_line(getattr(listing, "summary", "") or "")
    description = _one_line(getattr(listing, "description", "") or "")
    return {
        "title": _title_of(listing),
        "kind": kind_label(getattr(listing, "kind", "")),
        "version": _version_of(listing),
        "summary": summary or description,
        "description": description or summary,
        "url": str(url or "").strip(),
        "size": _one_line(getattr(listing, "file_size_label", "") or ""),
        "format": _one_line(getattr(listing, "file_format", "") or ""),
        "tags": joined_tags,
        "genre": joined_tags,
    }


def fit_caption(head: str, body: str, url: str, *, limit: int = CAPTION_LIMIT) -> str:
    """Join head, summary and link under Telegram's caption limit, keeping the link whole."""
    head = str(head or "").strip()
    body = str(body or "").strip()
    url = str(url or "").strip()

    def join(h: str, b: str) -> str:
        return "\n\n".join(part for part in (h, b, url) if part)

    if body and len(join(head, body)) > limit:
        fixed = len(join(head, ""))
        room = limit - fixed - (2 if fixed else 0)
        body = (body[: room - 1].rstrip() + "…") if room > 1 else ""
    text = join(head, body)
    if len(text) > limit:
        fixed = len(url)
        room = limit - fixed - (2 if fixed and url else 0)
        head = (head[: room - 1].rstrip() + "…") if room > 1 else ""
        text = join(head, "")
    if len(text) > limit:
        text = text[:limit]
    return text


def default_caption(listing, url: str) -> str:
    """The listing's own post: title, kind and version, tags, size, summary, site link."""
    head_lines = [f"«{_title_of(listing)}»"]
    meta = kind_label(getattr(listing, "kind", ""))
    version = _version_of(listing)
    if version:
        meta = f"{meta} · نسخه {version}" if meta else f"نسخه {version}"
    if meta:
        head_lines.append(meta)
    tags = _tags_of(listing)
    if tags:
        head_lines.append("برچسب ها: " + "، ".join(tags))
    size_parts = _size_of(listing)
    if size_parts:
        head_lines.append("حجم: " + " · ".join(size_parts))
    return fit_caption("\n".join(head_lines), _summary_of(listing), url)


def build_caption_text(listing, url: str, template: str | None = None) -> str:
    """The caption for a listing post; a custom template falls back to the default."""
    url = str(url or "").strip()
    template = (template or "").strip()
    if not template:
        return default_caption(listing, url)
    values = listing_values(listing, url)
    try:
        text = template.format(**values).strip()
    except (KeyError, IndexError, ValueError):
        text = default_caption(listing, url)
    if not text:
        text = default_caption(listing, url)
    if len(text) <= CAPTION_LIMIT:
        return text
    if url and url in text:
        return fit_caption(text.replace(url, "").strip(), "", url)
    return text[: CAPTION_LIMIT - 1].rstrip() + "…"


def build_patch_caption_text(listing, patch, url: str) -> str:
    """The caption for a new patch entry of an approved listing."""
    version = _one_line(getattr(patch, "version", "") or "")
    head = _one_line(getattr(patch, "title", "") or "")
    meta = kind_label(getattr(listing, "kind", ""))
    if version:
        meta = f"{meta} · نسخه {version}" if meta else f"نسخه {version}"
    head_lines = [f"بروزرسانی «{_title_of(listing)}»"]
    if meta:
        head_lines.append(meta)
    if head:
        head_lines.append(head)
    body = _one_line(getattr(patch, "body", "") or "")
    if len(body) > PATCH_BODY_LIMIT:
        body = body[: PATCH_BODY_LIMIT - 1].rstrip() + "…"
    return fit_caption("\n".join(head_lines), body, str(url or "").strip())


def is_photo_failure(error) -> bool:
    """True when a sendPhoto error is about the picture itself, so a text post can still go."""
    return bool(_PHOTO_ERROR.search(str(error or "")))


def _keyboard(url: str) -> str:
    return json.dumps({"inline_keyboard": [[{"text": BUTTON_TEXT, "url": url}]]},
                      ensure_ascii=False)


def send_post(caption: str, url: str, cover: str, channel: str, *, caller) -> dict:
    """Send one post through ``caller(method, params)``. Returns {ok, error}.

    With a cover the post is a photo post; with no cover, or when Telegram rejects the cover
    picture itself, it goes out as a text post whose site link brings the page preview.
    """
    base = {"chat_id": channel, "reply_markup": _keyboard(url)}
    last_error = ""
    if cover:
        params = dict(base, photo=cover, caption=caption)
        result = caller("sendPhoto", params)
        if isinstance(result, dict) and result.get("ok"):
            return {"ok": True, "error": ""}
        last_error = str((result or {}).get("error") or "") if isinstance(result, dict) else ""
        if not is_photo_failure(last_error):
            return {"ok": False, "error": last_error or "ارسال به تلگرام ناموفق بود."}
    params = dict(base, text=caption)
    result = caller("sendMessage", params)
    if isinstance(result, dict) and result.get("ok"):
        return {"ok": True, "error": ""}
    if isinstance(result, dict):
        return {"ok": False,
                "error": str(result.get("error") or last_error or "ارسال به تلگرام ناموفق بود.")}
    return {"ok": False, "error": "ارسال به تلگرام ناموفق بود."}
