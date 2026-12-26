"""Promo image from a listing's source page (release 80).

The owner's ask: on each game/listing page, look at the source site the listing comes from
and bring its promo picture (the page's og:image / twitter:image / banner or an image whose
name marks it as promo/cover/banner). The picture is downloaded once, converted to WebP and
stored under ``FRONTEND_DIR/data/uploads/promos/`` (outside the mirror sweep, which only
knows listing images), and the answer is cached in memory for a few hours so a page view
never waits on the source site twice. Nothing usable hides the block instead of guessing.
"""
from __future__ import annotations

import hashlib
import html as html_lib
import ipaddress
import os
import queue
import re
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from app.services import webp_media

CACHE_TTL_SECONDS = 6 * 3600
FETCH_TIMEOUT_SECONDS = 5
MAX_HTML_BYTES = 300 * 1024
MAX_IMAGE_BYTES = 2 * 1024 * 1024
PROMO_PREFIX = "/data/uploads/promos/"
DNS_TIMEOUT_SECONDS = 3.0
MAX_BACKGROUND_PENDING = 48

_META_IMAGE = [
    re.compile(r'<meta[^>]+(?:property|name)\s*=\s*["\'](?:og:image|og:image:url|og:image:secure_url)["\'][^>]*>', re.I),
    re.compile(r'<meta[^>]+(?:property|name)\s*=\s*["\'](?:twitter:image|twitter:image:src)["\'][^>]*>', re.I),
]
_CONTENT_ATTR = re.compile(r'content\s*=\s*["\']([^"\']+)["\']', re.I)
_LINK_IMAGE_SRC = re.compile(r'<link[^>]+rel\s*=\s*["\']image_src["\'][^>]*>', re.I)
_IMG_TAG = re.compile(r'<img\b[^>]*>', re.I)
_SRC_ATTR = re.compile(r'(?:src|data-src|data-original)\s*=\s*["\']([^"\']+)["\']', re.I)
_PROMO_HINT = re.compile(r'promo|banner|cover|header|hero|featured|poster|og-image|post-image', re.I)

_cache: dict[str, tuple[float, dict | None]] = {}
_lock = threading.Lock()
_pending: set[str] = set()
_refresh_queue: "queue.Queue[str]" = queue.Queue()
_workers_started = False


def _resolve_infos(host: str, timeout: float = DNS_TIMEOUT_SECONDS):
    """getaddrinfo with a hard deadline: blocked/poisoned DNS must never hang a worker."""
    box: list = []

    def run() -> None:
        try:
            box.append(socket.getaddrinfo(host, None))
        except OSError:
            box.append([])

    thread = threading.Thread(target=run, name="promo-dns", daemon=True)
    thread.start()
    thread.join(timeout)
    return box[0] if box else []


def _is_public_host(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    infos = _resolve_infos(host)
    if not infos:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def extract_promo_image(page_html: str, base_url: str = "") -> str:
    """The best candidate image address from a source page's HTML, or an empty string."""
    if not isinstance(page_html, str) or not page_html:
        return ""
    for pattern in _META_IMAGE:
        for tag in pattern.findall(page_html):
            match = _CONTENT_ATTR.search(tag)
            if match:
                value = html_lib.unescape(match.group(1)).strip()
                if value and not value.startswith("data:"):
                    return urljoin(base_url, value)
    for tag in _LINK_IMAGE_SRC.findall(page_html):
        match = re.search(r'href\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        if match:
            value = html_lib.unescape(match.group(1)).strip()
            if value and not value.startswith("data:"):
                return urljoin(base_url, value)
    fallback = ""
    for tag in _IMG_TAG.findall(page_html):
        match = _SRC_ATTR.search(tag)
        if not match:
            continue
        value = html_lib.unescape(match.group(1)).strip()
        if not value or value.startswith("data:"):
            continue
        candidate = urljoin(base_url, value)
        if _PROMO_HINT.search(tag) or _PROMO_HINT.search(value):
            return candidate
        if not fallback:
            fallback = candidate
    return fallback


def _fetch_html(url: str, timeout: int = FETCH_TIMEOUT_SECONDS) -> str:
    if not _is_public_host(url):
        return ""
    request = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; RitroHub/1.0; promo preview)",
        "Accept": "text/html,application/xhtml+xml;q=0.8,*/*;q=0.4",
        "Accept-Language": "fa,en;q=0.7",
    })
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_HTML_BYTES + 1)
        charset = "utf-8"
        try:
            charset = response.headers.get_content_charset() or "utf-8"
        except Exception:
            pass
    if not raw or len(raw) > MAX_HTML_BYTES:
        return ""
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def promo_dir() -> Path:
    return Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "promos"


def _download_webp(image_url: str, timeout: int = FETCH_TIMEOUT_SECONDS) -> str:
    if not _is_public_host(image_url):
        return ""
    request = Request(image_url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; RitroHub/1.0; promo preview)",
        "Accept": "image/webp,image/png,image/jpeg,image/*;q=0.7",
    })
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(MAX_IMAGE_BYTES + 1)
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        return ""
    try:
        converted = webp_media.to_webp(raw, max_side=webp_media.GALLERY_MAX_SIDE)
    except webp_media.ImageConvertError:
        return ""
    digest = hashlib.sha256(converted.data).hexdigest()
    root = promo_dir()
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{digest}.{converted.extension}"
    if not target.exists():
        target.write_bytes(converted.data)
    return f"{PROMO_PREFIX}{target.name}"


def _fetch_and_store(url: str, *, fetch_html=None, download=None, now=None, should_fetch=None):
    stamp = now if now is not None else time.time()
    get_html = fetch_html or _fetch_html
    get_image = download or _download_webp
    result = None
    try:
        if should_fetch is None or should_fetch(url):
            page = get_html(url)
            image_url = extract_promo_image(page, url)
            if image_url:
                local = get_image(image_url)
                if isinstance(local, str) and local.startswith(PROMO_PREFIX):
                    result = {"image": local, "url": url, "label": "تبلیغ"}
    except Exception:
        result = None
    with _lock:
        _cache[url] = (stamp, result)
    return result


def _refresh_worker() -> None:
    while True:
        url = _refresh_queue.get()
        try:
            _fetch_and_store(url)
        except Exception:
            pass
        finally:
            with _lock:
                _pending.discard(url)
            _refresh_queue.task_done()


def _schedule_refresh(url: str) -> None:
    """Queue one background promo fetch; the caller never waits on the source site."""
    global _workers_started
    with _lock:
        if url in _pending or len(_pending) >= MAX_BACKGROUND_PENDING:
            return
        _pending.add(url)
        if not _workers_started:
            _workers_started = True
            for i in range(2):
                threading.Thread(target=_refresh_worker, name=f"promo-refresh-{i}",
                                 daemon=True).start()
    _refresh_queue.put(url)


def public_promo(source_url: str, *, fetch_html=None, download=None, now=None,
                 should_fetch=None, background: bool = False) -> dict | None:
    """The source page's promo picture as a local WebP, or None when nothing usable exists.

    ``fetch_html`` and ``download`` are injectable for tests; in production they download
    the page and mirror the image. Negative answers are cached as well.

    Release 131: with ``background=True`` (the listing page path) the call only reads the
    cache and queues a refresh for a background worker; it returns the stale answer (or
    None) at once. External sites blocked/throttled from Iran used to hold a DB connection
    and a request thread per page view until every API call timed out (nginx 504).
    """
    url = str(source_url or "").strip()
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    stamp = now if now is not None else time.time()
    with _lock:
        cached = _cache.get(url)
    if cached and stamp - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    if background and fetch_html is None and download is None:
        _schedule_refresh(url)
        return cached[1] if cached else None
    return _fetch_and_store(url, fetch_html=fetch_html, download=download, now=now,
                            should_fetch=should_fetch)


def clear_cache() -> None:
    with _lock:
        _cache.clear()
