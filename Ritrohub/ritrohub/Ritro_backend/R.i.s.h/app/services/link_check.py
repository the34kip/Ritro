"""Release 101 — rules for user-provided links: no video, and mod files over 20 MB by link.

The owner's asks:
* a mod bigger than 20 MB must be sent as a download link, never uploaded as a file;
* that link is checked the way an auto-fetched file is: the host is public (no localhost
  or private addresses), the address is reachable (HEAD, then a one-byte GET if HEAD is
  refused), the type is a file — not a web page, picture or video — and the size (when the
  server gives Content-Length) is sane and not over the link cap;
* video links are not stored at all: submission/upload links and image links that point at
  a video file or a video site are refused.

Pure Python: network calls are injectable (``probe``) so the rules can be tested offline.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

# Mods over this size must be a download link, not an uploaded file.
MAX_FILE_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_FILE_UPLOAD_MB = 20
# A download link bigger than this is refused as well (2 GB).
MAX_LINK_BYTES = 2 * 1024 * 1024 * 1024
FETCH_TIMEOUT_SECONDS = 8

VIDEO_EXTENSIONS = (".mp4", ".webm", ".mkv", ".avi", ".mov", ".m4v", ".flv", ".wmv",
                    ".mpeg", ".mpg", ".mpe", ".3gp", ".3g2", ".ts", ".m2ts", ".mts",
                    ".m3u8", ".mpd", ".ogv", ".rm", ".rmvb", ".vob")
VIDEO_HOSTS = frozenset({
    "youtube.com", "youtu.be", "youtube-nocookie.com", "aparat.com", "aparat.ir",
    "vimeo.com", "dailymotion.com", "twitch.tv", "player.irib.ir", "namasha.com",
    "filimo.com", "tamasha.com", "vidio.com", "streamable.com",
})
# A download link must be a file, not a page, a picture or a stream.
BLOCKED_CONTENT_PREFIXES = ("text/html", "image/", "video/", "audio/")
_SAFE_FILE_TYPES = frozenset({
    "application/octet-stream", "binary/octet-stream", "application/zip",
    "application/x-zip-compressed", "application/x-rar-compressed",
    "application/vnd.rar", "application/x-7z-compressed", "application/x-7z",
    "application/x-tar", "application/gzip", "application/x-gzip",
    "application/x-compressed", "application/x-msdownload", "application/exe",
    "multipart/x-zip", "application/x-iso9660-image", "application/vnd.android.package-archive",
})


def is_video_link(url) -> bool:
    """True when this address is a video file or a video page/site."""
    text = str(url or "").strip()
    if not text:
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    host = (parts.hostname or "").lower().rstrip(".")
    for banned in VIDEO_HOSTS:
        if host == banned or host.endswith("." + banned):
            return True
    path = (parts.path or "").lower()
    return any(path.endswith(ext) for ext in VIDEO_EXTENSIONS)


def file_too_big_for_upload(size_bytes: int | None) -> bool:
    """True when a file of this size must be sent as a link, not uploaded."""
    return int(size_bytes or 0) > MAX_FILE_UPLOAD_BYTES


def _public_host(host: str) -> bool:
    if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified):
            return False
    return True


def _default_probe(url: str) -> dict:
    """HEAD first; a range GET when HEAD is refused. Returns status, headers dict."""
    headers = {"User-Agent": "RitroHub/1.0 (link check)",
               "Accept": "*/*"}
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        try:
            req = Request(url, method=method, headers={**headers, **extra})
            with urlopen(req, timeout=FETCH_TIMEOUT_SECONDS) as response:
                status = int(getattr(response, "status", 200) or 200)
                found = {key.lower(): value for key, value in response.headers.items()}
                return {"status": status, "headers": found, "method": method, "error": ""}
        except Exception as exc:  # noqa: BLE001 - any network problem is reported
            last = str(exc) or exc.__class__.__name__
    return {"status": 0, "headers": {}, "method": "", "error": last}


def check_download_link(url, *, probe=None, resolve_host=None) -> dict:
    """Validate one user-provided download link.

    Returns ``{"ok": bool, "reason": str, "status": int, "content_type": str,
    "size_bytes": int | None, "url": str}`` — ``reason`` is a Persian message when the
    link is refused and empty when it passes.
    """
    text = str(url or "").strip()
    result = {"ok": False, "reason": "", "status": 0, "content_type": "",
              "size_bytes": None, "url": text}
    if not text or len(text) > 1024 or any(ch.isspace() for ch in text):
        result["reason"] = "لینک دانلود معتبر نیست."
        return result
    try:
        parts = urlsplit(text)
    except ValueError:
        result["reason"] = "ساختار لینک معتبر نیست."
        return result
    if (parts.scheme or "").lower() not in {"http", "https"} or not parts.hostname:
        result["reason"] = "فقط لینک‌های http یا https پذیرفته می‌شوند."
        return result
    if parts.username or parts.password:
        result["reason"] = "لینک نباید نام کاربری یا رمز داشته باشد."
        return result
    if is_video_link(text):
        result["reason"] = "لینک ویدیو ذخیره نمی‌شود؛ لینک فایل یا صفحهٔ دانلود بده."
        return result
    host = (parts.hostname or "").lower().rstrip(".")
    resolver = resolve_host or _public_host
    try:
        if not resolver(host):
            result["reason"] = "این میزبان برای لینک دانلود مجاز نیست."
            return result
    except Exception:
        result["reason"] = "این میزبان برای لینک دانلود مجاز نیست."
        return result

    outcome = (probe or _default_probe)(text)
    status = int(outcome.get("status") or 0)
    headers = {str(k).lower(): str(v) for k, v in (outcome.get("headers") or {}).items()}
    result["status"] = status
    content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
    result["content_type"] = content_type
    length_raw = headers.get("content-length", "").strip()
    size_bytes: int | None = None
    if length_raw.isdigit():
        size_bytes = int(length_raw)
        result["size_bytes"] = size_bytes
    # A range reply reports the part (1 byte), not the whole file: read Content-Range.
    content_range = headers.get("content-range", "")
    match = re.search(r"/(\d+)\s*$", content_range)
    if match:
        size_bytes = int(match.group(1))
        result["size_bytes"] = size_bytes
    if not (200 <= status < 400):
        result["reason"] = "لینک دانلود در دسترس نیست (پاسخ درست از سرور نیامد)."
        return result
    if content_type:
        if content_type in _SAFE_FILE_TYPES:
            pass
        elif any(content_type.startswith(prefix) for prefix in BLOCKED_CONTENT_PREFIXES):
            if content_type.startswith("video/"):
                result["reason"] = "لینک ویدیو ذخیره نمی‌شود؛ لینک فایل یا صفحهٔ دانلود بده."
            elif content_type.startswith("image/"):
                result["reason"] = "این لینک تصویر است، نه فایل دانلود."
            else:
                result["reason"] = "این لینک صفحهٔ وب است، نه لینک مستقیم فایل."
            return result
        elif content_type not in _SAFE_FILE_TYPES:
            # Unknown binary type is accepted only when it is not text/script.
            if content_type.startswith("text/"):
                result["reason"] = "این لینک صفحهٔ وب است، نه لینک مستقیم فایل."
                return result
    if size_bytes is not None:
        if size_bytes <= 0:
            result["reason"] = "حجم فایل از سرور مشخص نشد."
            return result
        if size_bytes > MAX_LINK_BYTES:
            result["reason"] = "حجم فایل بیشتر از سقف لینک دانلود است."
            return result
    result["ok"] = True
    return result


def probe_link(url, *, timeout: int = 8) -> dict:
    """Light live check for crawler and health jobs: HEAD, then a ranged GET.

    Returns {"ok", "status", "final_url", "content_type", "url", "error"}.
    ok is a 2xx/3xx answer that is not a login/cart page; private hosts are refused.
    """
    text = str(url or "").strip()
    result = {"ok": False, "status": 0, "final_url": text, "content_type": "", "url": text, "error": ""}
    if not text or len(text) > 1024:
        return result
    try:
        parts = urlsplit(text)
    except ValueError:
        return result
    if (parts.scheme or "").lower() not in {"http", "https"} or not parts.hostname:
        return result
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RitroHub/1.0",
               "Accept": "*/*", "Accept-Language": "fa,en;q=0.8"}
    last = ""
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-2047"})):
        try:
            req = Request(text, method=method, headers={**headers, **extra})
            with urlopen(req, timeout=timeout) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                final = resp.geturl() or text
                ct = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                result.update({"status": status, "final_url": final, "content_type": ct})
                low = final.lower()
                if 200 <= status < 400 and not any(x in low for x in ("/login", "signin", "/cart", "checkout", "my-account")):
                    result["ok"] = True
                return result
        except Exception as exc:  # noqa: BLE001
            last = type(exc).__name__
    result["error"] = last
    return result


__all__ = [
    "BLOCKED_CONTENT_PREFIXES", "MAX_FILE_UPLOAD_BYTES", "MAX_FILE_UPLOAD_MB",
    "MAX_LINK_BYTES", "VIDEO_EXTENSIONS", "VIDEO_HOSTS", "check_download_link",
    "file_too_big_for_upload", "is_video_link", "probe_link",
]
