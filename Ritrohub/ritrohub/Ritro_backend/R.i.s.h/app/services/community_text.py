"""Pure helpers for the in-site community: media links, slugs, titles and author cards.

No database and no FastAPI imports here, so the rules can be tested on their own.

Media links follow the owner's existing comment rules exactly (app/services/video.py):
* an آپارات or یوتیوب link stays plain text and the first one becomes the click-to-load
  player (`video`);
* any other video host or video file link is replaced with «[لینک حذف شد]» in the shown
  text, while the stored body keeps the original for staff;
* a link to an image file (jpg/jpeg/png/webp/gif/avif) over a safe http(s) address becomes
  an image below the text (max three, the same link cap as comments) and is taken out of
  the text; anything that is not a safe http(s) image stays as plain text (never a link).
No HTML or markdown is ever parsed; the frontend renders the returned plain text with
Svelte's own escaping, so stored text cannot inject markup.
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime
from urllib.parse import urlsplit

from app.services.video import REMOVED_MARKER, sanitize_comment

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")
MAX_IMAGE_URL = 500
MAX_IMAGES = 3
TITLE_MIN = 3
TITLE_MAX = 120
SLUG_MAX = 70

IMAGE_FAILED_FA = "تصویر باز نشد؛ دیدن مستقیم تصویر"

_URL_RE = re.compile(r"https?://[^\s<>\"'«»\u200c]+|www\.[^\s<>\"'«»\u200c]+", re.IGNORECASE)
_TRAILING = ".,;:!?)]}»«،؛؟…"
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SLUG_KEEP = re.compile(r"[^0-9A-Za-z\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+")


def _trailing_cut(raw: str) -> tuple[str, str]:
    trimmed = raw.rstrip(_TRAILING)
    return trimmed, raw[len(trimmed):]


def _candidate(trimmed: str) -> str:
    return "https://" + trimmed if trimmed.lower().startswith("www.") else trimmed


def resolve_image_url(raw: str | None) -> str | None:
    """The safe image address, or None when the link is not a plainly identified image."""
    text = str(raw or "").strip()
    if not text or len(text) > MAX_IMAGE_URL or any(ch.isspace() for ch in text):
        return None
    candidate = _candidate(text)
    try:
        parts = urlsplit(candidate)
    except ValueError:
        return None
    if (parts.scheme or "").lower() not in {"http", "https"}:
        return None
    if parts.username or parts.password:
        return None
    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host or "." not in host or host == "localhost" or host.endswith(".local"):
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port not in (None, 80, 443):
        return None
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        return None
    path = (parts.path or "").lower()
    if not path.endswith(IMAGE_EXTENSIONS):
        return None
    if path.rsplit("/", 1)[-1] in IMAGE_EXTENSIONS:
        return None
    return candidate


def extract_images(text: str | None, limit: int = MAX_IMAGES) -> list[str]:
    """Safe image addresses found in plain text, in order, deduped, at most ``limit``.

    Used by comments as well as the community: any http(s) URL whose path ends in an
    image extension (query string allowed, e.g. Tenor/Giphy media links) counts.
    """
    cap = max(0, min(MAX_IMAGES, int(limit)))
    images: list[str] = []
    seen: set[str] = set()
    if cap <= 0:
        return images
    for match in _URL_RE.finditer(str(text or "")):
        trimmed, _tail = _trailing_cut(match.group(0))
        image = resolve_image_url(trimmed)
        if image and image not in seen:
            seen.add(image)
            images.append(image)
            if len(images) >= cap:
                break
    return images


def sanitize_community_body(body: str | None) -> dict:
    """What a topic or reply may show: text, one video (or None) and up to three images."""
    base = sanitize_comment(str(body or ""))
    text = base["text"]
    video = base["video"]
    removed = int(base["removed"] or 0)
    images: list[str] = []
    seen: set[str] = set()
    out: list[str] = []
    cursor = 0
    for match in _URL_RE.finditer(text):
        raw = match.group(0)
        trimmed, tail = _trailing_cut(raw)
        image = resolve_image_url(trimmed)
        out.append(text[cursor:match.start()])
        if image and image not in seen and len(images) < MAX_IMAGES:
            # The image is drawn under the text; the raw address is not repeated as text.
            seen.add(image)
            images.append(image)
            if tail:
                out.append(tail)
        else:
            out.append(raw)
        cursor = match.end()
    out.append(text[cursor:])
    shown = "".join(out)
    # Tidy spaces created where an image URL was taken out, without touching newlines.
    lines = [re.sub(r"[ \t]{2,}", " ", line).rstrip() for line in shown.replace("\r\n", "\n").split("\n")]
    return {"text": "\n".join(lines).strip(), "video": video, "images": images, "removed": removed}


def slugify_title(title: str | None) -> str:
    """A short URL slug from a Persian or Latin title; never empty."""
    text = _CONTROL.sub(" ", str(title or "")).strip().lower()
    slug = _SLUG_KEEP.sub("-", text).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if len(slug) > SLUG_MAX:
        slug = slug[:SLUG_MAX].rstrip("-")
    return slug or "topic"


def validate_title(raw: str | None) -> str:
    """Clean a topic title; raises ValueError with a Persian message when it is not usable."""
    text = _CONTROL.sub(" ", str(raw or "")).replace("\r\n", "\n")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < TITLE_MIN:
        raise ValueError("عنوان موضوع خیلی کوتاهه؛ حداقل سه حرف بنویس.")
    if len(text) > TITLE_MAX:
        raise ValueError(f"عنوان موضوع بیشتر از {TITLE_MAX} کاراکتر می‌شه؛ کوتاه‌ترش کن.")
    return text


def safe_avatar_url(raw: str | None) -> str:
    """Only a plain http(s) avatar address is passed through; anything else is dropped."""
    text = str(raw or "").strip()
    if not text or len(text) > 512 or any(ch.isspace() for ch in text):
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if (parts.scheme or "").lower() not in {"http", "https"} or not parts.hostname:
        return ""
    if parts.username or parts.password:
        return ""
    return text


def _month_year(value) -> tuple[int | None, int | None]:
    if not isinstance(value, datetime):
        return None, None
    return value.year, value.month


def build_author_card(user, *, topics_count: int = 0, posts_count: int = 0,
                      last_seen_at: datetime | None = None) -> dict:
    """The public-safe author card shown on every topic and post.

    Never an email, phone, role, provider id or xp. Level and achievements appear only
    when the account's own show_level switch is on; the join month, last-seen month and
    the two counts are always public.
    """
    username = str(getattr(user, "username", "") or "")
    display_name = str(getattr(user, "display_name", "") or username or "کاربر ریترو")
    public_id = str(getattr(user, "public_id", "") or "")
    avatar = safe_avatar_url(
        getattr(user, "steam_avatar_url", "") or getattr(user, "google_avatar_url", "")
        or getattr(user, "github_avatar_url", "") or ""
    )
    letter = display_name.strip()[:1] or "R"
    joined_year, joined_month = _month_year(getattr(user, "created_at", None))
    last = last_seen_at or getattr(user, "last_login_at", None)
    seen_year, seen_month = _month_year(last)
    card = {
        "public_id": public_id,
        "username": username,
        "display_name": display_name,
        "avatar_url": avatar,
        "monogram": letter.upper() if letter.isascii() else letter,
        "profile_url": f"/member/{public_id}" if public_id else "",
        "joined_year": joined_year,
        "joined_month": joined_month,
        "joined_at": getattr(user, "created_at", None).isoformat()
        if isinstance(getattr(user, "created_at", None), datetime) else None,
        "topics_count": max(0, int(topics_count or 0)),
        "posts_count": max(0, int(posts_count or 0)),
        "last_seen_year": seen_year,
        "last_seen_month": seen_month,
    }
    if bool(getattr(user, "show_level", True)):
        card["level"] = max(1, int(getattr(user, "level", 1) or 1))
        card["achievements"] = max(0, int(getattr(user, "achievements_count", 0) or 0))
    return card


__all__ = [
    "IMAGE_EXTENSIONS", "IMAGE_FAILED_FA", "MAX_IMAGES", "MAX_IMAGE_URL", "REMOVED_MARKER",
    "TITLE_MIN", "TITLE_MAX", "build_author_card", "extract_images", "resolve_image_url",
    "safe_avatar_url", "sanitize_community_body", "slugify_title", "validate_title",
]
