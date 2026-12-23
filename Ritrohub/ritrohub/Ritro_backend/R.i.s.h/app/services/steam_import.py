"""Steam store import for games (release 68).

The owner's ask: when a game is added in the panel, the site can read the game's own
Steam page — name, short and long description, system requirements, genres and release
info — and build the cover from the game's own Steam art: the portrait capsule is cut to
a centre square, the transparent Steam logo is laid centred at the bottom of that square
(about 70% wide, a small padding under it), the result is stored as the site's WebP cover
under ``data/uploads/listings`` and the Steam App ID is kept on the listing so a later
refresh can pull the images again.

No new dependency: plain stdlib ``urllib`` for the requests (short timeouts, size caps),
Pillow for the square/composite, and ``app.services.webp_media.to_webp`` for the site's
own cover format. Nothing here raises to its caller: every public function returns a
dict that carries ``ok`` and, on failure, a Persian ``error`` message and a short
``code`` (``bad_appid``, ``not_found``, ``network``, ``bad_response``, ``no_image``,
``save_failed``). Network reads go through an injectable ``get(url) -> bytes`` so tests
never touch the network.
"""
from __future__ import annotations

import difflib
import html
import json
import logging
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, UnidentifiedImageError

from app.services import webp_media

log = logging.getLogger("ritro.steam_service")

STEAM_APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"
STEAM_CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/{name}"
STEAM_SHARED_CDN = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/{name}"
STEAM_STORE_URL = "https://store.steampowered.com/app/{appid}/"
STEAM_SEARCH_URL = "https://store.steampowered.com/api/storesearch/"
FETCH_TIMEOUT_SECONDS = 12
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_HTML_BYTES = 2 * 1024 * 1024
SCREENSHOTS_MAX = 6
MAX_IMAGE_BYTES = 16 * 1024 * 1024
COVER_MAX_SIDE = 1000
LOGO_WIDTH_RATIO = 0.70
LOGO_MAX_HEIGHT_RATIO = 0.45
BOTTOM_PADDING_RATIO = 0.045
COVER_URL_PREFIX = "/data/uploads/listings/"
_USER_AGENT = "RitroHub/1.0 (steam import)"
_TRUSTED_IMAGE_HOSTS = ("cloudflare.steamstatic.com", "steamstatic.com", "akamaihd.net",
                        "steampowered.com")

# Field caps mirror app/services/downloads.py so a Steam value can be written without
# ever failing listing validation.
TITLE_MAX = 120
SUMMARY_MAX = 240
DESCRIPTION_MAX = 600
BODY_MAX = 20000
BODY_MIN = 20
REQUIREMENTS_MAX = 2000
MAX_GENRES = 12

MESSAGE_BAD_APPID = "شناسه یا لینک استیم درست نیست؛ یه عدد مثل 570 یا لینک صفحهٔ بازی توی استیم بفرست."
MESSAGE_NOT_FOUND = "استیم بازی‌ای با این شناسه پیدا نکرد."
MESSAGE_NETWORK = "به استیم وصل نشد؛ اتصال برقرار نشد یا خیلی طول کشید. چند لحظه بعد دوباره امتحان کن."
MESSAGE_BAD_RESPONSE = "استیم جواب درستی نداد؛ چند لحظه بعد دوباره امتحان کن."
MESSAGE_TOO_LARGE = "جواب استیم بیش از حد بزرگ بود."
MESSAGE_BAD_IMAGE = "تصویر استیم قابل خوندن نبود."
MESSAGE_NO_IMAGE = "استیم تصویر مناسبی برای کاور این بازی نداد؛ کاور عوض نشد."
MESSAGE_SAVE_FAILED = "ذخیرهٔ کاور روی سرور انجام نشد."


class SteamImportError(Exception):
    """An internal failure with a Persian message; public functions catch it."""

    def __init__(self, message: str, code: str = "bad_response"):
        super().__init__(message)
        self.message = message
        self.code = code


def _fail(message: str, code: str, appid: int | None = None) -> dict:
    return {"ok": False, "error": message, "code": code, "appid": appid}


def parse_appid(raw) -> int | None:
    """A Steam App ID from a bare number, a store URL or a steamcommunity app URL.

    ``570``, ``"570"``, ``https://store.steampowered.com/app/570/`` and
    ``https://store.steampowered.com/app/570/Dota_2/?snr=1`` all give ``570``. Anything
    else — a profile link, a word, zero or a negative number — gives ``None``.
    """
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if 0 < raw <= 2_147_483_647 else None
    text = str(raw or "").strip()
    if not text:
        return None
    if text.isdigit():
        value = int(text)
        return value if 0 < value <= 2_147_483_647 else None
    match = re.search(r"(?:store\.steampowered\.com|steamcommunity\.com)/app/(\d+)", text, re.IGNORECASE)
    if not match:
        match = re.match(r"^(?:steam://|app/)?/?app/(\d+)", text, re.IGNORECASE)
    if not match:
        match = re.match(r"^(\d+)[/?#].*$", text)
    if not match:
        return None
    value = int(match.group(1))
    return value if 0 < value <= 2_147_483_647 else None


def http_get(url: str, timeout: float = FETCH_TIMEOUT_SECONDS) -> bytes:
    """Read one URL with a short timeout and a hard size cap; raises on any failure."""
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/json, image/png, image/jpeg, image/webp, */*;q=0.5",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise SteamImportError(MESSAGE_TOO_LARGE, "bad_response")
    return data


def _try_get(fetch, url: str) -> bytes | None:
    """One best-effort download: missing or broken is ``None``, never an exception."""
    try:
        data = fetch(url)
    except Exception:
        return None
    if not data:
        return None
    return data


def fetch_app_details(appid: int, *, get=None) -> dict:
    """The ``data`` block of Steam's appdetails answer for one App ID.

    Raises ``SteamImportError`` with a Persian message; ``lookup`` is the catching
    wrapper the API uses.
    """
    fetch = get or http_get
    url = f"{STEAM_APPDETAILS_URL}?appids={int(appid)}&cc=us&l=english"
    try:
        raw = fetch(url)
    except SteamImportError:
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise SteamImportError(MESSAGE_NOT_FOUND, "not_found") from None
        raise SteamImportError(MESSAGE_NETWORK, "network") from None
    except Exception:
        raise SteamImportError(MESSAGE_NETWORK, "network") from None
    if not raw or len(raw) > MAX_JSON_BYTES:
        raise SteamImportError(MESSAGE_BAD_RESPONSE, "bad_response")
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, UnicodeDecodeError):
        raise SteamImportError(MESSAGE_BAD_RESPONSE, "bad_response") from None
    entry = payload.get(str(int(appid))) if isinstance(payload, dict) else None
    if not isinstance(entry, dict) or not entry.get("success"):
        raise SteamImportError(MESSAGE_NOT_FOUND, "not_found")
    data = entry.get("data")
    if not isinstance(data, dict) or not str(data.get("name") or "").strip():
        raise SteamImportError(MESSAGE_NOT_FOUND, "not_found")
    return data


_BLOCK_BREAK = re.compile(r"(?i)<\s*(?:br\s*/?|/\s*(?:p|div|li|ul|ol|h[1-6]|tr|td|th|table|blockquote))\s*>")
_ANY_TAG = re.compile(r"<[^>]{0,400}>")


def html_to_text(value) -> str:
    """Steam's HTML description as plain text with one item per line.

    Block ends become line breaks, every other tag is dropped (so «<strong>CPU</strong>:»
    stays «CPU:»), entities are decoded and runs of blank lines collapse to one.
    """
    text = str(value or "")
    if not text.strip():
        return ""
    text = _BLOCK_BREAK.sub("\n", text)
    text = _ANY_TAG.sub("", text)
    text = html.unescape(text)
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line:
            out.append(line)
        elif out and out[-1] != "":
            out.append("")
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out).strip()


def _clip(text, limit: int) -> str:
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    cut = value[:limit]
    # Prefer ending on a line or word boundary so a clipped description stays readable.
    for mark in ("\n", ". ", " "):
        index = cut.rfind(mark)
        if index >= int(limit * 0.6):
            return cut[:index].rstrip()
    return cut.rstrip()


def _names(items, limit: int = 20) -> list[str]:
    out: list[str] = []
    for item in items or []:
        if isinstance(item, dict):
            value = str(item.get("description") or "").strip()
        else:
            value = str(item or "").strip()
        if value and value not in out:
            out.append(value)
        if len(out) >= limit:
            break
    return out


# Steam genre names that are not a valid site tag (e.g. «Animation & Modeling»): keep
# the words, drop what the tag rule refuses, so a genre written here can always be saved
# by the editor and registered as an approved site tag.
_GENRE_BAD = re.compile(r"[^\w\u0600-\u06FF#+\-.\u200c ]+")


def genre_tag_name(raw) -> str:
    """One Steam genre as a site tag name (cap 30, «&» becomes «and»)."""
    value = str(raw or "").replace("&", " and ")
    value = _GENRE_BAD.sub(" ", value)
    value = " ".join(value.split())
    return value[:30].strip()


def genre_tag_names(genres, *, limit: int = MAX_GENRES) -> list[str]:
    """Steam genres cleaned and deduplicated as site tag names (case/slug-insensitive)."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in genres or []:
        name = genre_tag_name(raw)
        if not name:
            continue
        key = name.casefold().replace("-", " ").replace("_", " ")
        key = " ".join(key.replace("\u200c", " ").split())
        if key in seen:
            continue
        seen.add(key)
        out.append(name)
        if len(out) >= max(1, int(limit or MAX_GENRES)):
            break
    return out


def _requirements(data: dict) -> tuple[str, str]:
    pc = data.get("pc_requirements") if isinstance(data.get("pc_requirements"), dict) else {}
    minimum = _clip(html_to_text(pc.get("minimum") or ""), REQUIREMENTS_MAX)
    recommended = _clip(html_to_text(pc.get("recommended") or ""), REQUIREMENTS_MAX)
    if not minimum and not recommended:
        # A few pages carry the text in their plain fields only.
        minimum = _clip(html_to_text(data.get("requirements_min") or ""), REQUIREMENTS_MAX)
    return minimum, recommended


def logo_url(appid: int) -> str:
    """The transparent game logo on Steam's CDN (may be a 404; callers tolerate it)."""
    return STEAM_CDN.format(appid=int(appid), name="logo.png")


def _trusted_image(value) -> str:
    text = str(value or "").strip()
    if not text.startswith("https://"):
        return ""
    host = text.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0].lower()
    if not any(host == allowed or host.endswith("." + allowed) for allowed in _TRUSTED_IMAGE_HOSTS):
        return ""
    return text


def trailer_items(data: dict | None, *, limit: int = SCREENSHOTS_MAX) -> list[dict]:
    """External trailer links from an appdetails ``data`` block (release 108).

    Each entry is ``{"url", "kind" ("mp4" or "webm"), "name", "thumbnail"}``. The ``max``
    mp4 is preferred, then the ``max`` webm; only trusted Steam hosts are kept. The link
    is stored as an external video entry and is never downloaded.
    """
    data = data or {}
    out: list[dict] = []
    seen: set[str] = set()
    for movie in data.get("movies") or []:
        if not isinstance(movie, dict):
            continue
        url = ""
        kind = ""
        for name, key in (("mp4", "mp4"), ("webm", "webm")):
            source = movie.get(key)
            if not isinstance(source, dict):
                continue
            candidate = _trusted_image(source.get("max") or source.get("480") or "")
            if candidate:
                url = candidate
                kind = name
                break
        if not url:
            continue
        key_url = url.split("?", 1)[0]
        if key_url in seen:
            continue
        seen.add(key_url)
        out.append({
            "url": url,
            "kind": kind,
            "name": str(movie.get("name") or "").strip()[:120],
            "thumbnail": _trusted_image(movie.get("thumbnail") or ""),
        })
        if len(out) >= max(1, int(limit or SCREENSHOTS_MAX)):
            break
    return out


def screenshot_urls(data: dict | None, *, limit: int = SCREENSHOTS_MAX) -> list[str]:
    """Trusted Steam screenshot URLs from an appdetails ``data`` block (deduped, capped).

    Video links live in ``trailer_items`` (external gallery entries, never downloaded).
    """
    data = data or {}
    out: list[str] = []
    seen: set[str] = set()
    for shot in data.get("screenshots") or []:
        if not isinstance(shot, dict):
            continue
        url = _trusted_image(shot.get("path_full") or shot.get("path_thumbnail") or "")
        if not url:
            continue
        key = url.split("?", 1)[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(url)
        if len(out) >= max(1, int(limit or SCREENSHOTS_MAX)):
            break
    return out


_STEAM_SHOT_RE = re.compile(r"https?://[^\s\"'<>]+?/ss_[a-f0-9]{20,}[^\s\"'<>]*", re.IGNORECASE)
_SHOT_SIZE_RE = re.compile(r"(ss_[a-f0-9]{20,})\.\d+x\d+\.(jpg|jpeg|png|webp)", re.IGNORECASE)


def screenshots_via_html(appid: int, *, get=None, limit: int = SCREENSHOTS_MAX) -> list[str]:
    """Fallback: scrape the public store page for screenshot URLs (size-capped).

    The page is read once with the usual short timeout, cut to ``MAX_HTML_BYTES`` and
    only trusted Steam screenshot URLs are kept (size suffix stripped, deduped).
    """
    fetch = get or http_get
    url = f"{STEAM_STORE_URL.format(appid=int(appid))}?cc=us&l=english"
    raw = _try_get(fetch, url)
    if not raw:
        return []
    text = raw[:MAX_HTML_BYTES].decode("utf-8", "replace")
    text = text.replace("\\/", "/").replace("\\u002F", "/")
    out: list[str] = []
    seen: set[str] = set()
    for match in _STEAM_SHOT_RE.finditer(text):
        raw_url = match.group(0)
        raw_url = _SHOT_SIZE_RE.sub(r"\1.\2", raw_url)
        url = _trusted_image(raw_url)
        if not url:
            continue
        key = url.split("?", 1)[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(url)
        if len(out) >= max(1, int(limit or SCREENSHOTS_MAX)):
            break
    return out


def gallery_images(appid: int, data: dict | None = None, *, get=None,
                   limit: int = SCREENSHOTS_MAX) -> list[str]:
    """Screenshots from appdetails, falling back to the store page HTML when empty."""
    shots = screenshot_urls(data, limit=limit)
    if shots:
        return shots
    return screenshots_via_html(appid, get=get, limit=limit)


def cover_candidates(appid: int, data: dict | None = None) -> list[str]:
    """Where the cover art is tried, best first: the portrait capsule, then the header.

    Steam's portrait library capsule is not part of appdetails, so its two CDN names are
    tried first; the API's own capsule/header images stand in when they are missing.
    """
    data = data or {}
    # Release 74: Steam moved store art to the shared.akamai.steamstatic.com CDN; the old
    # cloudflare host still answers for many apps, so both are tried before the API images.
    urls = [
        STEAM_SHARED_CDN.format(appid=int(appid), name="library_600x900_2x.jpg"),
        STEAM_CDN.format(appid=int(appid), name="library_600x900_2x.jpg"),
        STEAM_SHARED_CDN.format(appid=int(appid), name="library_600x900.jpg"),
        STEAM_CDN.format(appid=int(appid), name="library_600x900.jpg"),
    ]
    for key in ("capsule_imagev5", "header_image", "capsule_image"):
        value = _trusted_image(data.get(key))
        if value and value not in urls:
            urls.append(value)
    return urls


def lookup(raw_appid, *, get=None) -> dict:
    """Parse one Steam page and return the fields the panel previews and apply fills.

    Never raises: ``{"ok": True, ...}`` with the parsed fields, or
    ``{"ok": False, "error": <Persian>, "code": ...}``.
    """
    appid = parse_appid(raw_appid)
    if not appid:
        return _fail(MESSAGE_BAD_APPID, "bad_appid")
    try:
        data = fetch_app_details(appid, get=get)
    except SteamImportError as exc:
        return _fail(exc.message, exc.code, appid)
    except Exception:
        return _fail(MESSAGE_NETWORK, "network", appid)
    try:
        short = html_to_text(data.get("short_description") or "")
        about = html_to_text(data.get("about_the_game") or data.get("detailed_description") or "")
        minimum, recommended = _requirements(data)
        release = data.get("release_date") if isinstance(data.get("release_date"), dict) else {}
        candidates = cover_candidates(appid, data)
        shots = gallery_images(appid, data, get=get)
        return {
            "ok": True,
            "appid": appid,
            "store_url": STEAM_STORE_URL.format(appid=appid),
            "name": _clip(data.get("name") or "", TITLE_MAX),
            "summary": _clip(short, SUMMARY_MAX),
            "description": _clip(short, DESCRIPTION_MAX),
            "body": _clip(about or short, BODY_MAX),
            "short_description": _clip(short, SUMMARY_MAX),
            "genres": _names(data.get("genres"), MAX_GENRES),
            "categories": _names(data.get("categories"), 20),
            "developers": [str(v).strip() for v in (data.get("developers") or []) if str(v).strip()][:10],
            "publishers": [str(v).strip() for v in (data.get("publishers") or []) if str(v).strip()][:10],
            "release_date": str(release.get("date") or "").strip(),
            "coming_soon": bool(release.get("coming_soon")),
            "is_free": bool(data.get("is_free")),
            "requirements_min": minimum,
            "requirements_recommended": recommended,
            "screenshots": shots,
            "gallery_images": shots,
            "trailers": trailer_items(data),
            "header_image": _trusted_image(data.get("header_image")),
            "capsule_image": _trusted_image(data.get("capsule_image")),
            "capsule_imagev5": _trusted_image(data.get("capsule_imagev5")),
            "logo_url": logo_url(appid),
            "cover_source_url": candidates[0] if candidates else "",
            "cover_candidates": candidates,
        }
    except Exception:
        return _fail(MESSAGE_BAD_RESPONSE, "bad_response", appid)


def _load_logo(logo_bytes: bytes) -> Image.Image | None:
    try:
        with Image.open(BytesIO(logo_bytes)) as probe:
            probe.load()
            return probe.convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _paste_logo(square: Image.Image, logo: Image.Image) -> Image.Image:
    """Lay the logo centred at the bottom: ~70% of the square's width, small padding."""
    side = square.width
    target_width = max(1, int(round(side * LOGO_WIDTH_RATIO)))
    max_height = max(1, int(round(side * LOGO_MAX_HEIGHT_RATIO)))
    scale = min(target_width / max(1, logo.width), max_height / max(1, logo.height))
    logo_width = max(1, int(round(logo.width * scale)))
    logo_height = max(1, int(round(logo.height * scale)))
    resized = logo.resize((logo_width, logo_height), Image.Resampling.LANCZOS)
    padding = int(round(side * BOTTOM_PADDING_RATIO))
    x = (side - logo_width) // 2
    y = max(0, side - padding - logo_height)
    layer = Image.new("RGBA", square.size, (0, 0, 0, 0))
    layer.paste(resized, (x, y), resized)
    return Image.alpha_composite(square, layer)


def square_cover(image_bytes: bytes, logo_bytes: bytes | None = None) -> bytes:
    """Centre-square crop of an artwork image plus an optional bottom logo, as WebP.

    Raises ``SteamImportError`` when the bytes are not an image Pillow can open.
    """
    try:
        with Image.open(BytesIO(image_bytes)) as probe:
            probe.load()
            art = probe.convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError):
        raise SteamImportError(MESSAGE_BAD_IMAGE, "no_image") from None
    width, height = art.size
    if width <= 0 or height <= 0:
        raise SteamImportError(MESSAGE_BAD_IMAGE, "no_image")
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    square = art.crop((left, top, left + side, top + side))
    if side > COVER_MAX_SIDE:
        square = square.resize((COVER_MAX_SIDE, COVER_MAX_SIDE), Image.Resampling.LANCZOS)
    if logo_bytes:
        logo = _load_logo(logo_bytes)
        if logo is not None and logo.width > 0 and logo.height > 0:
            square = _paste_logo(square, logo)
    buffer = BytesIO()
    square.save(buffer, format="PNG")
    converted = webp_media.to_webp(buffer.getvalue(), max_side=webp_media.COVER_MAX_SIDE)
    return converted.data


def cover_dir() -> Path:
    """The same folder the panel's own cover upload writes to."""
    return Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "listings"


def save_cover(data: bytes, *, directory: Path | str | None = None) -> str:
    """Write one WebP cover under the site's uploads and return its public path."""
    root = Path(directory) if directory is not None else cover_dir()
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}.webp"
    (root / name).write_bytes(data)
    return f"{COVER_URL_PREFIX}{name}"


def download_cover(appid: int, data: dict | None = None, *, get=None,
                   directory: Path | str | None = None) -> dict:
    """Fetch the best artwork, add the Steam logo if it exists, store a square WebP cover.

    Never raises: ``{"ok": True, "cover_url": "/data/uploads/listings/<id>.webp", ...}``
    or ``{"ok": False, "error": <Persian>, "code": ...}``.
    """
    fetch = get or http_get
    logo_raw = _try_get(fetch, logo_url(appid))
    last_error = MESSAGE_NO_IMAGE
    for url in cover_candidates(appid, data):
        raw = _try_get(fetch, url)
        if not raw:
            log.info("steam cover candidate missing for appid %s: %s", appid, url)
            continue
        try:
            cover_bytes = square_cover(raw, logo_raw)
        except SteamImportError as exc:
            last_error = exc.message
            log.warning("steam cover candidate unreadable for appid %s: %s (%s)", appid, url, exc.message)
            continue
        except Exception:
            last_error = MESSAGE_BAD_IMAGE
            log.exception("steam cover failed for appid %s: %s", appid, url)
            continue
        try:
            cover_url = save_cover(cover_bytes, directory=directory)
        except OSError:
            log.exception("steam cover could not be written for appid %s", appid)
            return {"ok": False, "error": MESSAGE_SAVE_FAILED, "code": "save_failed"}
        return {
            "ok": True,
            "cover_url": cover_url,
            "source_url": url,
            "logo": bool(logo_raw),
            "bytes": len(cover_bytes),
        }
    log.warning("steam cover failed for appid %s: %s", appid, last_error)
    return {"ok": False, "error": last_error, "code": "no_image"}

# --- Steam title search (release 78): match a crawled game name to a Steam App ID -----

_NAME_NOISE = {
    "دانلود", "بازی", "کامل", "فارسی", "ساز", "فارسیساز", "نسخه", "رایگان", "جدید",
    "دانلودبازی", "download", "game", "games", "pc", "full", "version", "free", "the",
    "and", "of", "for", "apk", "android", "mod", "repack",
}
_NAME_RE = re.compile(r"[^0-9a-z\u0600-\u06FF ]+")


def normalize_title(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    text = _NAME_RE.sub(" ", text)
    return " ".join(text.split())


def _title_query(title: str) -> str:
    normalized = normalize_title(title)
    words = [word for word in normalized.split() if word not in _NAME_NOISE]
    cleaned = " ".join(words).strip()
    return cleaned or normalized


def match_title(title: str, *, get=None, threshold: float = 0.86) -> dict:
    """Find the best Steam store App ID for a game name; never raises.

    A couple of query variants are tried (cleaned title first, then the raw title). The
    best candidate must be an exact normalized match or score at least ``threshold`` by
    SequenceMatcher, so a loosely related popular game is never picked by accident.
    """
    queries: list[str] = []
    for candidate in (_title_query(title), str(title or "").strip()):
        candidate = " ".join(candidate.split())
        if candidate and candidate not in queries:
            queries.append(candidate)
    fetch = get or http_get
    best: dict | None = None
    for query in queries[:2]:
        url = f"{STEAM_SEARCH_URL}?term={urllib.parse.quote(query)}&l=english&cc=US"
        try:
            raw = fetch(url)
            payload = json.loads(raw.decode("utf-8", "replace")) if raw else {}
        except Exception:
            continue
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            continue
        for item in items[:10]:
            if not isinstance(item, dict):
                continue
            try:
                appid = int(item.get("id") or 0)
            except (TypeError, ValueError):
                continue
            name = str(item.get("name") or "").strip()
            if appid <= 0 or not name:
                continue
            score = difflib.SequenceMatcher(None, normalize_title(query),
                                            normalize_title(name)).ratio()
            if normalize_title(query) == normalize_title(name):
                score = 1.0
            if score < threshold:
                continue
            if best is None or score > best.get("score", 0):
                best = {"appid": appid, "name": name, "score": round(score, 3), "query": query}
        if best is not None and best.get("score", 0) >= 0.95:
            break
    return best or {}


def artwork_urls(appid: int, data: dict | None = None) -> dict:
    """The trusted Steam artwork URLs for one app, one per art type (owner 14:59-15:00).

    cover (2:3 library_600x900), capsule (1232x706 library_capsule), header (460x215),
    hero (library_hero), logo (transparent game logo). The caller tries each URL in
    order and tolerates a miss; wrong-guest art never falls into another slot.
    """
    data = data or {}
    aid = int(appid)
    shared = STEAM_SHARED_CDN
    banner = ""
    for key in ("header_image", "capsule_imagev5", "capsule_image"):
        value = _trusted_image(data.get(key))
        if value:
            banner = value
            break
    return {
        "banner_url": banner,
        "header_url": shared.format(appid=aid, name="header.jpg"),
        "capsule_url": shared.format(appid=aid, name="library_capsule_2x.jpg"),
        "capsule_small_url": shared.format(appid=aid, name="library_capsule.jpg"),
        "hero_url": shared.format(appid=aid, name="library_hero_2x.jpg"),
        "hero_small_url": shared.format(appid=aid, name="library_hero.jpg"),
        "cover_url": shared.format(appid=aid, name="library_600x900_2x.jpg"),
        "logo_url": logo_url(aid),
    }


def steam_company_lookup(appid: int) -> dict:
    """Steam appdetails developers/publishers for one App ID (empty on failure)."""
    try:
        data = fetch_app_details(int(appid))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {"developers": data.get("developers") or [], "publishers": data.get("publishers") or []}


def apply_steam_companies(db, listing, appid: int | None = None) -> list[str]:
    """Record the listing's developer/publisher from Steam appdetails instead of a fixed name."""
    from app.services import companies as company_service
    aid = int(appid or getattr(listing, "steam_appid", 0) or 0)
    if not aid or listing is None:
        return []
    lookup = steam_company_lookup(aid)
    entries = company_service.steam_company_entries(lookup, limit=3) if lookup else []
    if not entries:
        return []
    rows = company_service.ensure_steam_companies(db, entries=entries)
    if not rows:
        return []
    try:
        company_service.ensure_for_listing(db, listing, company_id=rows[0].id)
    except Exception:
        pass
    listing.companies = [{"name": e.get("name"), "logo": e.get("logo") or "", "url": e.get("url") or ""}
                         for e in entries if e.get("name")]
    db.flush()
    return [str(e.get("name")) for e in entries if e.get("name")]
