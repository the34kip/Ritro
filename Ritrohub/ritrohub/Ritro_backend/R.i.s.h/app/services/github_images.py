"""Listing covers and gallery images served from the public GitHub images repo.

The owner asked (2026-12-22) that game covers and gallery images live in the public
repo ``the34kip/ritro-images`` and be linked from there instead of the small main
server, and that covers never hotlink Steam's CDN (blocked for Iranian visitors).
The same bytes are reachable two ways:

* jsDelivr: ``https://cdn.jsdelivr.net/gh/<repo>@<branch>/<path>`` (default base)
* raw:      ``https://raw.githubusercontent.com/<repo>/<branch>/<path>``

Paths keep the old upload layout (``listings/<name>``, ``mirrored/<name>``,
``gallery/<name>``) and Steam covers pulled off hotlinking live under
``covers/<listing-id>-<sha1[:8]>.<ext>``.

Configuration (environment or Settings):
  ``GITHUB_IMAGES_REPO``    default ``the34kip/ritro-images``
  ``GITHUB_IMAGES_BRANCH``  default ``main``
  ``GITHUB_IMAGES_BASE``    optional base URL override
  ``GITHUB_IMAGES_TOKEN``   optional GitHub token with contents:write on the repo

Without a token uploads are skipped and local paths are left exactly as they are;
``sync_listings`` can still rewrite paths whose file is already in the repo.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from pathlib import Path
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest
from urllib.parse import urlsplit

LOCAL_PREFIX = "/data/uploads/"
STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")
DEFAULT_REPO = "the34kip/ritro-images"
DEFAULT_BRANCH = "main"
STEAM_COVER_DIR = "covers"
_LOCAL_RE = re.compile(r"/data/uploads/[A-Za-z0-9._/\-]+")


def _settings_value(name: str, default: str = "") -> str:
    value = os.getenv(name.upper(), "")
    if value:
        return str(value).strip()
    try:
        from app.core.config import settings
        return str(getattr(settings, name.lower(), "") or "").strip()
    except Exception:
        return default


def repo() -> str:
    return _settings_value("github_images_repo", "") or DEFAULT_REPO


def branch() -> str:
    return _settings_value("github_images_branch", "") or DEFAULT_BRANCH


def base_url() -> str:
    base = _settings_value("github_images_base", "")
    if base:
        return base.rstrip("/")
    return f"https://cdn.jsdelivr.net/gh/{repo()}@{branch()}"


def raw_base_url() -> str:
    return f"https://raw.githubusercontent.com/{repo()}/{branch()}"


def token() -> str:
    value = _settings_value("github_images_token", "")
    if value:
        return value
    try:
        from app.core.config import settings
        return str(getattr(settings, "github_api_token", "") or "").strip()
    except Exception:
        return ""


def is_local_upload(value) -> bool:
    return isinstance(value, str) and value.startswith(LOCAL_PREFIX)


def is_steam_url(value) -> bool:
    if not isinstance(value, str) or not value.startswith("http"):
        return False
    try:
        host = urlsplit(value).netloc.lower()
    except ValueError:
        return False
    return any(name in host for name in STEAM_HOSTS)


def repo_path(local_path: str) -> str:
    """``/data/uploads/listings/a.webp`` -> ``listings/a.webp`` (no traversal)."""
    rel = str(local_path or "").strip()
    if rel.startswith(LOCAL_PREFIX):
        rel = rel[len(LOCAL_PREFIX):]
    rel = rel.lstrip("/")
    if not rel or ".." in rel.split("/") or "\\" in rel:
        raise ValueError("bad image path")
    return rel


def public_url(value) -> str:
    """The repo URL for a local upload path (or an already-relative repo path)."""
    if isinstance(value, str) and (value.startswith("http://") or value.startswith("https://")):
        return value
    try:
        rel = repo_path(value)
    except ValueError:
        return str(value or "")
    return f"{base_url()}/{urlparse.quote(rel, safe='/')}"


def steam_cover_rel(listing_id: int, url: str) -> str:
    """Deterministic repo path for a Steam URL hotlinked as a listing cover."""
    path = urlsplit(url).path
    name = path.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        ext = "jpg"
    digest = hashlib.sha1(str(url).encode()).hexdigest()[:8]
    return f"{STEAM_COVER_DIR}/{int(listing_id)}-{digest}.{ext}"


def _local_abs(local_path: str) -> Path:
    front = os.getenv("FRONTEND_DIR") or "/app/site"
    return Path(front) / "data" / "uploads" / repo_path(local_path)


def _headers() -> dict:
    headers = {"User-Agent": "RitroHub/1.0 (github images)", "Accept": "application/vnd.github+json"}
    tok = token()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    return headers


def _api(path: str) -> str:
    return f"https://api.github.com/repos/{repo()}/contents/{urlparse.quote(path, safe='/')}"


def exists(rel_path: str, *, timeout: int = 12) -> bool:
    """True when the file is already served from the repo (jsDelivr or raw)."""
    rel = str(rel_path or "").lstrip("/")
    if not rel:
        return False
    for base in (base_url(), raw_base_url()):
        url = f"{base}/{urlparse.quote(rel, safe='/')}"
        try:
            req = urlrequest.Request(url, method="HEAD", headers={"User-Agent": "RitroHub/1.0"})
            with urlrequest.urlopen(req, timeout=timeout) as response:
                ctype = (response.headers.get("Content-Type") or "").lower()
                if int(getattr(response, "status", 200) or 200) == 200 and ctype.startswith("image/"):
                    return True
        except Exception:
            continue
    return False


def upload_bytes(rel_path: str, data: bytes, *, message: str = "", timeout: int = 25) -> bool:
    """Commit one file into the images repo with the GitHub contents API."""
    tok = token()
    if not tok or not data:
        return False
    rel = str(rel_path or "").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return False
    payload = {
        "message": message or f"images: add {rel}",
        "content": base64.b64encode(data).decode("ascii"),
        "branch": branch(),
    }
    headers = _headers()
    headers["Content-Type"] = "application/json"
    # Existing path needs its sha to overwrite; an existing identical path can be skipped.
    try:
        req = urlrequest.Request(_api(rel) + f"?ref={urlparse.quote(branch())}", headers=headers)
        with urlrequest.urlopen(req, timeout=timeout) as response:
            existing = json.loads(response.read().decode("utf-8"))
        if isinstance(existing, dict) and existing.get("sha"):
            return True
    except urlerror.HTTPError as exc:
        if exc.code != 404:
            return False
    except Exception:
        return False
    try:
        req = urlrequest.Request(_api(rel), data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="PUT")
        with urlrequest.urlopen(req, timeout=timeout) as response:
            response.read()
        return True
    except Exception:
        return False


def upload_local_file(local_path: str) -> str:
    """Upload one local uploads file to the repo; returns its public URL or ``""``."""
    try:
        rel = repo_path(local_path)
        path = _local_abs(local_path)
        if not path.is_file():
            return ""
        if exists(rel):
            return public_url(rel)
        data = path.read_bytes()
        if not upload_bytes(rel, data):
            return ""
        return public_url(rel)
    except Exception:
        return ""


def publish_local(local_path: str) -> str:
    """Return a repo URL for a just-saved local image, or the local path unchanged."""
    url = upload_local_file(str(local_path or ""))
    return url or str(local_path or "")


def _rewrite(value, mapping: dict):
    if isinstance(value, str):
        if value in mapping:
            return mapping[value], 1
        return value, 0
    if isinstance(value, list):
        total = 0
        items = []
        for item in value:
            new, count = _rewrite(item, mapping)
            total += count
            items.append(new)
        return items, total
    if isinstance(value, dict):
        total = 0
        out = {}
        for key, item in value.items():
            new, count = _rewrite(item, mapping)
            total += count
            out[key] = new
        return out, total
    return value, 0


def local_paths_in(value) -> set[str]:
    blob = json.dumps(value, ensure_ascii=False, default=str)
    return set(_LOCAL_RE.findall(blob))


def sync_listings(db, *, dry_run: bool = False, upload: bool = True,
                  steam_covers: bool = True) -> dict:
    """Rewrite listing images to the images repo; uploads local files when a token exists.

    Covers that still hotlink Steam get their image pulled into ``covers/`` by uploading
    it to the repo (when a token is set) and pointed at the repo URL. Everything is
    skipped for a value whose repo file cannot be confirmed, so a rewrite never points
    at a missing image.
    """
    from app import models as M

    rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
    local_paths: set[str] = set()
    steam_covers: list[tuple[int, str]] = []
    for row in rows:
        local_paths |= local_paths_in([row.images or [], row.gallery_media or [], row.pro_appearance or {}])
        imgs = list(row.images or [])
        if imgs and is_steam_url(str(imgs[0])):
            steam_covers.append((int(row.id), str(imgs[0])))
    mapping: dict[str, str] = {}
    skipped: list[str] = []
    for path in sorted(local_paths):
        rel = repo_path(path)
        if upload and not exists(rel):
            uploaded = upload_local_file(path)
            if uploaded:
                mapping[path] = uploaded
                continue
        if exists(rel):
            mapping[path] = public_url(rel)
        else:
            skipped.append(path)
    if steam_covers and upload and token():
        for listing_id, url in steam_covers:
            if url in mapping:
                continue
            rel = steam_cover_rel(listing_id, url)
            if exists(rel):
                mapping[url] = public_url(rel)
                continue
            try:
                req = urlrequest.Request(url, headers={"User-Agent": "RitroHub/1.0 (cover fetch)"})
                with urlrequest.urlopen(req, timeout=20) as response:
                    raw = response.read(8 * 1024 * 1024)
                if raw and upload_bytes(rel, raw, message=f"images: cover for listing {listing_id}"):
                    mapping[url] = public_url(rel)
                else:
                    skipped.append(url[:120])
            except Exception:
                skipped.append(url[:120])
    elif steam_covers:
        for listing_id, url in steam_covers:
            rel = steam_cover_rel(listing_id, url)
            if exists(rel):
                mapping[url] = public_url(rel)
    changed_listings = 0
    changed_refs = 0
    for row in rows:
        images, c1 = _rewrite(list(row.images or []), mapping)
        media, c2 = _rewrite(list(row.gallery_media or []), mapping)
        appearance, c3 = _rewrite(row.pro_appearance, mapping) if row.pro_appearance else (row.pro_appearance, 0)
        refs = c1 + c2 + c3
        if refs:
            changed_listings += 1
            changed_refs += refs
            if not dry_run:
                row.images = images
                row.gallery_media = media
                row.pro_appearance = appearance
    if changed_refs and not dry_run:
        db.commit()
    return {
        "local_paths": len(local_paths),
        "steam_covers": len(steam_covers),
        "mapped": len(mapping),
        "skipped": skipped[:30],
        "listings_changed": changed_listings,
        "refs_changed": changed_refs,
        "dry_run": bool(dry_run),
    }


__all__ = [
    "base_url", "branch", "exists", "is_local_upload", "is_steam_url", "local_paths_in",
    "public_url", "publish_local", "raw_base_url", "repo", "repo_path", "steam_cover_rel",
    "sync_listings", "token", "upload_bytes", "upload_local_file",
]
