"""Signed, session-checked delivery of files the site hosts (release 77).

A listing part may point at a file this site hosts: a path under ``/data/downloads/...``
(or the full https address of that same path on this site, or on the configured download
server). Such files are never written into the page as a link. Instead the click asks the
API for a short-lived signed token bound to the signed-in account
(``/api/download/<token>``), the API counts the download, and that endpoint either
streams the file from ``FRONTEND_DIR/data`` or, when ``DOWNLOAD_BASE_URL`` is set, answers
with a short-lived signed URL on the separate download server. Moving the files to that
server later only changes ``DOWNLOAD_BASE_URL``: stored part paths stay
``/data/downloads/...`` and the API routes do not change.

External http(s) links (a mod's own page on its source site) are not touched here: they
stay direct links exactly as before.

Everything in this module is pure Python (no database, no network). The two filesystem
helpers at the bottom only touch ``FRONTEND_DIR/data``.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from app.core.config import settings

HOSTED_PREFIX = "/data/downloads/"
HOSTED_KEY_PREFIX = "downloads/"
TOKEN_VERSION = 1
DEFAULT_TTL_SECONDS = 300
MIN_TTL_SECONDS = 30
MAX_TTL_SECONDS = 3600
_SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._\-\u0600-\u06FF]+")


class DownloadTokenError(ValueError):
    """A refused download token; ``code`` is a short stable token for the client."""

    def __init__(self, message: str, code: str = "invalid"):
        super().__init__(message)
        self.message = message
        self.code = code


def _safe_key(key: str) -> bool:
    """True for a relative storage key with no traversal, no empty or dotted segment."""
    text = str(key or "")
    if not text or "\\" in text or "\x00" in text or text.startswith("/"):
        return False
    for raw in text.split("/"):
        part = unquote(raw)
        if not part or part in (".", "..") or "/" in part or "\\" in part or "\x00" in part:
            return False
    return True


def _remote_base() -> str:
    return str(getattr(settings, "download_base_url", "") or "").strip().rstrip("/")


def _own_hosts() -> set[str]:
    hosts: set[str] = set()
    base = str(getattr(settings, "public_base_url", "") or "").strip().lower()
    if base:
        host = (urlsplit(base).hostname or "").lower()
        if host:
            hosts.add(host)
            hosts.add(host[4:] if host.startswith("www.") else "www." + host)
    dl = _remote_base().lower()
    if dl:
        host = (urlsplit(dl).hostname or "").lower()
        if host:
            hosts.add(host)
    return hosts


def hosted_key(url: str) -> str | None:
    """The storage key under FRONTEND_DIR/data for a site-hosted part URL, else None.

    Accepted as hosted:
      * ``/data/downloads/<name>`` (the canonical stored form);
      * an absolute URL on this site's own host (PUBLIC_BASE_URL) with that path;
      * a URL under DOWNLOAD_BASE_URL whose path starts with ``downloads/`` (when the base
        itself has a path prefix, that prefix is stripped first).
    Everything else (an external source-site link) returns None.
    """
    text = str(url or "").strip()
    if not text:
        return None

    def from_path(path: str) -> str | None:
        clean = str(path or "").split("#", 1)[0].split("?", 1)[0]
        if not clean.startswith(HOSTED_PREFIX):
            return None
        rest = clean[len("/data/"):]  # "downloads/<name>"
        if not _safe_key(rest) or not rest.startswith(HOSTED_KEY_PREFIX):
            return None
        return rest

    if text.startswith("/"):
        if text.startswith("//") or "\\" in text:
            return None
        return from_path(text)

    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    if (parts.scheme or "").lower() not in {"http", "https"}:
        return None
    host = (parts.hostname or "").lower()
    if not host:
        return None
    base = _remote_base()
    if base:
        base_parts = urlsplit(base)
        if host == (base_parts.hostname or "").lower() and parts.port == base_parts.port:
            base_path = (base_parts.path or "").rstrip("/")
            path = parts.path or ""
            if base_path:
                if path.startswith(base_path + "/"):
                    rest = path[len(base_path) + 1:]
                    if _safe_key(rest) and rest.startswith(HOSTED_KEY_PREFIX):
                        return rest
            else:
                rest = path.lstrip("/")
                if _safe_key(rest) and rest.startswith(HOSTED_KEY_PREFIX):
                    return rest
    if host in _own_hosts():
        return from_path(parts.path)
    return None


def is_hosted(url: str) -> bool:
    return hosted_key(url) is not None


def canonical_part_url(url: str) -> str:
    """Store hosted links as the site-relative ``/data/downloads/...`` path.

    An admin may paste the full https address of the same file; both resolve to the same
    stored path, so moving to a download server later never touches stored rows. External
    links are returned unchanged.
    """
    key = hosted_key(url)
    if key is None:
        return str(url or "").strip()
    return f"/data/{key}"


def public_part(part) -> dict:
    """One part as the public API may hand it out: no raw address for hosted files."""
    if not isinstance(part, dict):
        return {"label": "", "url": "", "hosted": False}
    url = str(part.get("url") or "").strip()
    label = str(part.get("label") or "")
    size = str(part.get("size") or "").strip()
    if url and is_hosted(url):
        out = {"label": label, "url": "", "hosted": True}
    else:
        out = {"label": label, "url": url, "hosted": False}
    # Release 118: keep the part's own size in the public payload too.
    if size:
        out["size"] = size[:24]
    return out


def public_parts(parts) -> list[dict]:
    return [public_part(part) for part in (parts or []) if isinstance(part, dict)]


def public_first_part(raw_url: str) -> tuple[str, bool]:
    """(url, hosted): url is "" for no link or for a hosted link; hosted tells which."""
    url = str(raw_url or "").strip()
    if url and is_hosted(url):
        return "", True
    return url, False


# --- storage and readiness ----------------------------------------------------------

def data_root() -> Path:
    """The data folder this API serves /data from (FRONTEND_DIR/data, default /app/site)."""
    return Path(os.getenv("FRONTEND_DIR") or "/app/site").resolve() / "data"


def local_file(key: str) -> Path | None:
    """The file on disk for a storage key, or None when the key is unsafe."""
    if not _safe_key(key) or not str(key).startswith(HOSTED_KEY_PREFIX):
        return None
    root = data_root()
    rel = Path(*[unquote(part) for part in str(key).split("/")])
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target


def remote_enabled() -> bool:
    return bool(_remote_base())


def storage_mode() -> str:
    return str(getattr(settings, "download_storage_mode", "local") or "local").strip().lower()


def is_ready(key: str) -> bool:
    """Whether this hosted part can be served right now.

    Local mode: the file must exist under FRONTEND_DIR/data and not be empty.
    Remote mode: DOWNLOAD_BASE_URL must be set (the configured download server).
    """
    if remote_enabled():
        return True
    if storage_mode() == "remote":
        return False
    path = local_file(key)
    try:
        return bool(path and path.is_file() and path.stat().st_size > 0)
    except OSError:
        return False


# --- signed tokens and remote URLs --------------------------------------------------

def _signing_key() -> bytes:
    raw = str(getattr(settings, "download_signing_key", "") or "").strip() or str(settings.secret_key)
    return hashlib.sha256(b"ritro-download-v1:" + raw.encode("utf-8")).digest()


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _sign(data: bytes) -> str:
    return _b64e(hmac.new(_signing_key(), data, hashlib.sha256).digest())


def token_ttl() -> int:
    try:
        value = int(getattr(settings, "download_token_ttl_seconds", DEFAULT_TTL_SECONDS) or DEFAULT_TTL_SECONDS)
    except (TypeError, ValueError):
        value = DEFAULT_TTL_SECONDS
    return max(MIN_TTL_SECONDS, min(value, MAX_TTL_SECONDS))


def download_filename(key: str, fallback: str = "") -> str:
    """A safe attachment name for a hosted file (the file's own base name)."""
    raw = str(fallback or "").strip()
    if raw:
        candidate = raw
    else:
        candidate = unquote(str(key or "").rsplit("/", 1)[-1])
    candidate = candidate.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    candidate = _SAFE_FILENAME.sub("-", candidate).strip("-.")
    return (candidate or "download.bin")[:140]


def issue_token(*, user_id: int, listing_id: int, key: str, edition_id: int | None,
                part: int, filename: str = "", now: float | None = None) -> str:
    stamp = int(now if now is not None else time.time())
    payload = {
        "v": TOKEN_VERSION,
        "u": int(user_id),
        "l": int(listing_id),
        "k": str(key),
        "e": int(edition_id) if edition_id else 0,
        "p": max(1, int(part or 1)),
        "f": str(filename or ""),
        "x": stamp + token_ttl(),
        "n": os.urandom(6).hex(),
    }
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return f"{_b64e(body)}.{_sign(body)}"


def verify_token(token: str, *, now: float | None = None) -> dict:
    text = str(token or "").strip()
    if "." not in text:
        raise DownloadTokenError("لینک دانلود معتبر نیست.", "invalid")
    encoded, signature = text.rsplit(".", 1)
    try:
        body = _b64d(encoded)
    except Exception:  # noqa: BLE001 - any malformed token is simply invalid
        raise DownloadTokenError("لینک دانلود معتبر نیست.", "invalid") from None
    if not hmac.compare_digest(signature, _sign(body)):
        raise DownloadTokenError("لینک دانلود معتبر نیست.", "invalid")
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:  # noqa: BLE001
        raise DownloadTokenError("لینک دانلود معتبر نیست.", "invalid") from None
    if not isinstance(payload, dict) or payload.get("v") != TOKEN_VERSION:
        raise DownloadTokenError("لینک دانلود معتبر نیست.", "invalid")
    if not payload.get("k") or not _safe_key(str(payload.get("k"))):
        raise DownloadTokenError("لینک دانلود معتبر نیست.", "invalid")
    stamp = int(now if now is not None else time.time())
    if int(payload.get("x") or 0) < stamp:
        raise DownloadTokenError("زمان این لینک دانلود تمام شده؛ دوباره دانلود رو بزن.", "expired")
    return payload


def remote_signed_url(key: str, *, now: float | None = None, path: str | None = None) -> str:
    """The short-lived address on the separate download server (DOWNLOAD_BASE_URL).

    Release 78: the public path of a file on the download server is
    ``Download/<Kind>/<game-or-title-slug>/<version-or-filename>`` (built by
    ``storage_public_path`` / ``storage_path_for_listing``). ``path`` is that public
    path; when it is omitted the stored key is used unchanged, which keeps older links
    and tests working. ``exp`` and ``sig`` let the download server check the link:
    HMAC-SHA256(signing key, "<public path>:<exp>") as hex.
    """
    base = _remote_base()
    if not base:
        return ""
    target = str(path or key or "").strip().lstrip("/")
    if not _safe_key(target):
        return ""
    stamp = int(now if now is not None else time.time())
    expires = stamp + token_ttl()
    sig = hmac.new(_signing_key(), f"{target}:{expires}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{base}/{quote(target, safe='/')}?exp={expires}&sig={sig}"


# --- download-server path scheme (release 78, box.ritrohub.ir) --------------------

KIND_FOLDERS = {
    "game": "Game",
    "featured": "Game",
    "mod": "Mod",
    "localization": "Localization",
    "tool": "Tool",
}
_PATH_STRIP = re.compile(r"[^a-z0-9\u0600-\u06FF.]+")


def _path_segment(value: str, *, fallback: str = "file") -> str:
    """One safe path segment: no slash, no traversal, readable Persian/Latin words."""
    text = unicodedata.normalize("NFKC", str(value or "")).lower().strip()
    text = _PATH_STRIP.sub("-", text)
    text = re.sub(r"-{2,}", "-", text)
    text = re.sub(r"\.{2,}", ".", text)
    text = text.strip("-._")
    return (text or fallback)[:120]


def storage_public_path(*, kind: str, title: str, version: str = "",
                        filename: str = "", game_title: str = "") -> str:
    """The one mapping from a hosted part to its public path on the download server.

    Format: ``Download/<Kind>/<game-or-title-slug>/<version-or-filename>`` — for example
    ``Download/Localization/Deadlock/v13``. A mod/localization/tool uses its game's title
    slug when one is known (``game_title``), otherwise its own title; the last segment is
    the listing's version label when set, else the file name.
    """
    folder = KIND_FOLDERS.get(str(kind or "").strip().lower(), "Other")
    slug = _path_segment(game_title if str(game_title or "").strip() else title, fallback="item")
    tail_raw = str(version or "").strip() or str(filename or "").strip()
    tail = _path_segment(tail_raw, fallback="file")
    return f"Download/{folder}/{slug}/{tail}"


def storage_path_for_listing(listing, *, filename: str = "", game_title: str = "") -> str:
    """``storage_public_path`` for one DownloadListing-like object."""
    return storage_public_path(
        kind=str(getattr(listing, "kind", "") or ""),
        title=str(getattr(listing, "title", "") or ""),
        version=str(getattr(listing, "version", "") or ""),
        filename=filename,
        game_title=game_title,
    )
