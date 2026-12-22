"""Steam gallery media for listings (release 108).

One listing's gallery can hold images and external video links. This module decides
what goes in it from a Steam lookup:

* **trailers** (``lookup["trailers"]``, built by ``steam_import.trailer_items``) are
  external mp4/webm links only — never downloaded or stored;
* every image is tagged with its **orientation** (``square`` / ``portrait`` /
  ``landscape``) from dimensions we actually know: the URL's own size suffix, the
  known Steam CDN art sizes, or a measured image; an extreme ratio (more than 3:1
  either way, such as a thin logo strip) is skipped;
* the poster / header / logo type art is converted to **WebP** (Pillow, quality 80,
  alpha kept) and uploaded to the separate download server when remote storage is on
  (``DOWNLOAD_STORAGE_MODE=remote`` + ``DOWNLOAD_BASE_URL``); when it is not configured
  or the upload fails, the original Steam link is kept;
* screenshots stay external links (only their orientation is tagged).

Every network or Pillow failure is swallowed and falls back to the Steam URL: building
a listing's gallery never breaks a crawl or an import.
"""
from __future__ import annotations

import hashlib
import os
import re
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, UnidentifiedImageError

from app.core.config import settings

SQUARE = "square"
PORTRAIT = "portrait"
LANDSCAPE = "landscape"

# A ratio wider than 3:1 (or taller than 1:3) is an extreme strip/logo, not gallery art.
MAX_RATIO = 3.0
# Within ±15% of 1:1 counts as square.
SQUARE_TOLERANCE = 0.15

WEBP_QUALITY = 80
WEBP_METHOD = 6
FETCH_TIMEOUT_SECONDS = 12
MAX_FETCH_BYTES = 16 * 1024 * 1024
IMAGES_LIMIT = 6
VIDEOS_LIMIT = 6
MEDIA_LIMIT = 12
REMOTE_IMAGE_PREFIX = "Images/steam"
UPLOAD_TOKEN_ENV = "DOWNLOAD_UPLOAD_TOKEN"

_SIZE_SUFFIX_RE = re.compile(r"\.(\d{2,5})x(\d{2,5})\.(?:jpe?g|png|webp)$", re.IGNORECASE)
_POSTER_RE = re.compile(r"library_600x900(_2x)?\.(?:jpe?g|png|webp)$", re.IGNORECASE)
_HEADER_RE = re.compile(r"(?:header|capsule_image)\.(?:jpe?g|png)$", re.IGNORECASE)
_CAPSULE_RE = re.compile(r"capsule_(\d{2,4})x(\d{2,4})\.(?:jpe?g|png)$", re.IGNORECASE)
_MOVIE_RE = re.compile(r"(movie(?:480|_max))(?:_v\d+)?\.(?:jpe?g|png)$", re.IGNORECASE)


def classify_orientation(width, height) -> str:
    """``square`` / ``portrait`` / ``landscape``, or ``""`` for a missing or extreme size."""
    try:
        w = int(width or 0)
        h = int(height or 0)
    except (TypeError, ValueError):
        return ""
    if w <= 0 or h <= 0:
        return ""
    ratio = w / h
    if ratio > MAX_RATIO or ratio < (1.0 / MAX_RATIO):
        return ""
    if abs(ratio - 1.0) <= SQUARE_TOLERANCE:
        return SQUARE
    return LANDSCAPE if ratio > 1.0 else PORTRAIT


def _file_name(url: str) -> str:
    try:
        return os.path.basename(urlsplit(str(url or "")).path)
    except ValueError:
        return ""


def known_dimensions(url) -> tuple[int, int] | None:
    """(width, height) when the Steam CDN URL itself names a known size, else None."""
    name = _file_name(url)
    if not name:
        return None
    match = _POSTER_RE.search(name)
    if match:
        return (1200, 1800) if match.group(1) else (600, 900)
    match = _SIZE_SUFFIX_RE.search(name)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = _CAPSULE_RE.search(name)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = _MOVIE_RE.search(name)
    if match:
        return (480, 270) if match.group(1) == "movie480" else (1280, 720)
    if _HEADER_RE.search(name):
        return (460, 215)
    return None


def image_entry(url: str, *, kind: str = "image", name: str = "", thumbnail: str = "",
                width=None, height=None) -> dict | None:
    """One gallery entry, or None when its known ratio is extreme and it is skipped."""
    text = str(url or "").strip()
    if not text.startswith(("http://", "https://")):
        return None
    known = known_dimensions(text)
    if width in (None, 0) and height in (None, 0) and known:
        width, height = known
    orientation = classify_orientation(width, height)
    if width and height and not orientation:
        return None
    entry = {
        "url": text,
        "type": kind,
        "orientation": orientation,
        "width": int(width) if width else None,
        "height": int(height) if height else None,
        "name": str(name or "")[:120],
        "thumbnail": str(thumbnail or ""),
    }
    return entry


# --- WebP conversion + remote storage -------------------------------------------------

def to_webp_bytes(raw: bytes) -> tuple[bytes, int, int]:
    """Convert image bytes to WebP quality 80 keeping alpha; raises on unreadable bytes."""
    with Image.open(BytesIO(raw)) as probe:
        probe.load()
        has_alpha = probe.mode in ("RGBA", "LA") or (
            probe.mode == "P" and "transparency" in probe.info)
        image = probe.convert("RGBA" if has_alpha else "RGB")
        width, height = image.size
    buffer = BytesIO()
    image.save(buffer, format="WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
    return buffer.getvalue(), width, height


def _remote_base() -> str:
    return str(getattr(settings, "download_base_url", "") or "").strip().rstrip("/")


def remote_store_ready() -> bool:
    """Remote storage is configured for images: mode remote and a base URL set."""
    mode = str(getattr(settings, "download_storage_mode", "local") or "local").strip().lower()
    return mode == "remote" and bool(_remote_base())


def upload_target(path: str) -> str:
    base = str(getattr(settings, "download_upload_url", "") or "").strip().rstrip("/")
    if not base:
        base = _remote_base()
    if not base:
        return ""
    return f"{base}/{str(path).lstrip('/')}"


def public_image_url(path: str) -> str:
    base = _remote_base()
    if not base:
        return ""
    return f"{base}/{str(path).lstrip('/')}"


def _default_uploader(url: str, data: bytes, *, content_type: str = "image/webp") -> bool:
    token = (str(getattr(settings, "download_upload_token", "") or "").strip()
             or str(os.getenv(UPLOAD_TOKEN_ENV, "") or "").strip())
    headers = {"Content-Type": content_type, "User-Agent": "RitroHub/1.0 (gallery upload)"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, method="PUT", headers=headers)
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        status = int(getattr(response, "status", 200) or 200)
    return 200 <= status < 300


def _default_fetch(url: str, *, timeout: int = FETCH_TIMEOUT_SECONDS) -> bytes | None:
    request = urllib.request.Request(
        url.strip(),
        headers={"User-Agent": "RitroHub/1.0 (gallery art)",
                 "Accept": "image/png,image/jpeg,image/webp,*/*;q=0.6"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_FETCH_BYTES + 1)
    if not raw or len(raw) > MAX_FETCH_BYTES:
        return None
    return raw


def store_webp(data: bytes, path: str, *, uploader=None) -> str:
    """Upload one WebP to the download server; returns its public URL or ``""``."""
    path = str(path or "").lstrip("/")
    if not path or not data:
        return ""
    target = upload_target(path)
    if not target:
        return ""
    put = uploader or _default_uploader
    try:
        ok = put(target, data)
    except Exception:
        return ""
    if ok is False:
        return ""
    return public_image_url(path)


def store_artwork(appid: int, kind: str, url: str, *, fetch=None, uploader=None) -> dict | None:
    """Download one Steam artwork URL, save it as WebP on the download server.

    Returns ``{"url", "width", "height"}`` on success, None when remote storage is not
    configured or anything failed (the caller then keeps the original Steam URL).
    """
    if not remote_store_ready():
        return None
    text = str(url or "").strip()
    if not text:
        return None
    getter = fetch or _default_fetch
    try:
        raw = getter(text)
    except Exception:
        return None
    if not raw:
        return None
    try:
        webp, width, height = to_webp_bytes(raw)
    except (UnidentifiedImageError, OSError, ValueError):
        return None
    name = f"{REMOTE_IMAGE_PREFIX}/{int(appid)}/{kind}.webp"
    public = store_webp(webp, name, uploader=uploader)
    if not public:
        return None
    return {"url": public, "width": width, "height": height}


# --- building a Steam gallery ---------------------------------------------------------

def _artwork_sources(appid: int, lookup: dict) -> list[tuple[str, str]]:
    """(kind, url) for poster, header and logo art, best first, deduped."""
    from app.services import steam_import

    lookup = lookup or {}
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    poster = ""
    for url in steam_import.cover_candidates(int(appid), lookup):
        trusted = steam_import._trusted_image(url)
        if trusted and _POSTER_RE.search(_file_name(trusted)):
            poster = trusted
            break
    if poster:
        out.append(("poster", poster))
        seen.add(poster)

    for kind, url in (("header", lookup.get("header_image") or ""),
                      ("logo", lookup.get("logo_url") or "")):
        trusted = steam_import._trusted_image(url)
        if trusted and trusted not in seen:
            out.append((kind, trusted))
            seen.add(trusted)
    return out


def build_gallery(appid: int, lookup: dict, *, cover_url: str = "", fetch=None,
                  uploader=None, probe=None, store: bool = True) -> dict:
    """Images + tagged media entries (with external trailers) for one Steam lookup.

    ``probe(url) -> (width, height) | None`` is an optional size probe for screenshots
    whose dimensions the URL does not carry. ``store=False`` skips any remote upload.
    """
    lookup = lookup or {}
    images: list[str] = []
    media: list[dict] = []

    def add_image(url: str, *, width=None, height=None, name: str = "") -> None:
        if len(images) >= IMAGES_LIMIT or len(media) >= MEDIA_LIMIT:
            return
        entry = image_entry(url, width=width, height=height, name=name)
        if entry is None:
            return
        if any(existing.get("url") == entry["url"] for existing in media):
            return
        images.append(entry["url"])
        media.append(entry)

    cover = str(cover_url or "").strip()
    if cover.startswith(("/data/", "/assets/")):
        # A locally built square cover: orientation is square by construction.
        if len(images) < IMAGES_LIMIT:
            images.append(cover)
            media.append({"url": cover, "type": "image", "orientation": SQUARE,
                          "width": None, "height": None, "name": "", "thumbnail": ""})

    for kind, url in _artwork_sources(int(appid), lookup):
        stored = None
        if store and remote_store_ready():
            stored = store_artwork(int(appid), kind, url, fetch=fetch, uploader=uploader)
        if stored:
            add_image(stored["url"], width=stored.get("width"), height=stored.get("height"))
        else:
            add_image(url)

    for shot in lookup.get("screenshots") or []:
        url = str(shot or "").strip()
        if not url.startswith("https://"):
            continue
        width = height = None
        known = known_dimensions(url)
        if known:
            width, height = known
        elif probe is not None:
            try:
                measured = probe(url)
            except Exception:
                measured = None
            if measured:
                width, height = measured
        add_image(url, width=width, height=height)

    for trailer in lookup.get("trailers") or []:
        if len(media) >= MEDIA_LIMIT:
            break
        if not isinstance(trailer, dict):
            continue
        url = str(trailer.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        thumbnail = str(trailer.get("thumbnail") or "").strip()
        thumb_dims = known_dimensions(thumbnail) if thumbnail else None
        entry = {
            "url": url,
            "type": "video",
            "orientation": classify_orientation(*(thumb_dims or (None, None))),
            "width": thumb_dims[0] if thumb_dims else None,
            "height": thumb_dims[1] if thumb_dims else None,
            "name": str(trailer.get("name") or "")[:120],
            "thumbnail": thumbnail,
            "video_kind": str(trailer.get("kind") or ""),
        }
        media.append(entry)
    return {"images": images, "gallery_media": media}


__all__ = [
    "IMAGES_LIMIT", "LANDSCAPE", "MEDIA_LIMIT", "PORTRAIT", "SQUARE", "VIDEOS_LIMIT",
    "build_gallery", "classify_orientation", "image_entry", "known_dimensions",
    "public_image_url", "remote_store_ready", "store_artwork", "store_webp",
    "to_webp_bytes", "upload_target",
]
