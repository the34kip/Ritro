"""Mirror remote listing / brand images onto this server (release 46).

The owner's ask: when staff save a listing (cover/images), the site logo or the
background with an external http(s) URL, the backend downloads that image once into
``FRONTEND_DIR/data/uploads/mirrored/<sha256>.<ext>`` and stores the local
``/data/uploads/mirrored/...`` path instead of the external URL. No new dependency:
a plain ``urllib`` request with a short timeout, Pillow verifies the bytes, and the
accepted kinds are PNG, JPEG, WebP and GIF up to 8 MB. If the download fails, or the
bytes are not one of those images, the original URL is kept, so a save never breaks.

``cleanup_unreferenced`` sweeps the mirrored folder and deletes files no listing, brand
logo or background points at any more; ``release_unused`` does that for the paths one
edit just dropped, and is called after a listing edit has committed.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request

from sqlalchemy.orm import Session

from app.services import url_guard
from app.services.webp_media import ImageConvertError, to_webp

MAX_MIRROR_BYTES = 2 * 1024 * 1024
FETCH_TIMEOUT_SECONDS = 8
MIRROR_URL_PREFIX = "/data/uploads/mirrored/"
_SAFE_NAME = re.compile(r"^[0-9a-f]{64}\.(png|jpg|webp|gif)$")
# Release 106: copying remote images onto this server is off by default. Only the main
# cover (the first image of a listing) is still mirrored; a gallery/logo/background/avatar
# keeps its original remote URL unless RIT_MIRROR_IMAGES=1 turns the old behaviour back on.
MIRROR_IMAGES_ENV = "RIT_MIRROR_IMAGES"
_TRUTHY = {"1", "true", "yes", "on"}


def mirror_all_enabled() -> bool:
    """True only when the operator set RIT_MIRROR_IMAGES to a truthy value (default 0)."""
    return str(os.getenv(MIRROR_IMAGES_ENV, "0")).strip().lower() in _TRUTHY


def mirror_dir() -> Path:
    return Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "mirrored"


def is_remote_url(value) -> bool:
    if not isinstance(value, str):
        return False
    value = value.strip()
    if not value or value.startswith("//"):
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def is_mirror_path(value) -> bool:
    return isinstance(value, str) and value.startswith(MIRROR_URL_PREFIX)


def _download_converted(url: str, *, timeout: int = FETCH_TIMEOUT_SECONDS):
    """Fetch one remote image and return its WebP conversion, or None on any failure."""
    try:
        request = Request(
            url.strip(),
            headers={
                "User-Agent": "RitroHub/1.0 (image mirror)",
                "Accept": "image/png,image/jpeg,image/webp,image/gif,image/*;q=0.8",
            },
        )
        url_guard.validate_public_url(url.strip())
        with url_guard.open_public(request, timeout=timeout) as response:
            raw = response.read(MAX_MIRROR_BYTES + 1)
        if not raw or len(raw) > MAX_MIRROR_BYTES:
            return None
        # Release 49: every mirrored image is stored as WebP (animated GIFs stay GIF).
        # A file Pillow cannot open is not mirrored: the original URL is kept, as before.
        return to_webp(raw, max_side=1280)
    except ImageConvertError:
        return None
    except Exception:
        # Any network or size problem: keep the original URL and never fail the save.
        return None


def validate_remote_image(url: str, *, timeout: int = FETCH_TIMEOUT_SECONDS) -> bool:
    """Check a remote image link without storing it (release 106 gallery validation)."""
    if not is_remote_url(url):
        return False
    return _download_converted(url, timeout=timeout) is not None


def mirror_url(url: str, *, timeout: int = FETCH_TIMEOUT_SECONDS) -> str:
    """Download one remote image and return its local path; keep the URL on any failure."""
    if not is_remote_url(url):
        return url
    converted = _download_converted(url, timeout=timeout)
    if converted is None:
        return url
    stored = converted.data
    extension = converted.extension
    digest = hashlib.sha256(stored).hexdigest()
    target_root = mirror_dir()
    target_root.mkdir(parents=True, exist_ok=True)
    target = target_root / f"{digest}.{extension}"
    if not target.exists():
        target.write_bytes(stored)
    return f"{MIRROR_URL_PREFIX}{digest}.{extension}"


def mirror_urls(urls) -> list[str]:
    """Mirror remote URLs in a list; local paths pass through unchanged.

    Release 106: by default only the first image (the main cover) is mirrored and the
    rest keep their original remote URL. RIT_MIRROR_IMAGES=1 restores mirroring all.
    """
    out: list[str] = []
    mirror_all = mirror_all_enabled()
    cover_done = False
    for value in urls or []:
        if not isinstance(value, str) or not value.strip():
            continue
        text = value.strip()
        if mirror_all or not cover_done:
            out.append(mirror_url(text))
            cover_done = True
        else:
            out.append(text)
    return out


def validate_and_mirror_images(urls) -> list[str]:
    """Release 101: a user-provided image link is checked before it is saved.

    Release 106: only the main cover (the first image) is downloaded and stored as WebP
    under /data/uploads/mirrored/; every other image (the gallery) is still checked — it
    must load as a real image and must not be a video — but keeps its original remote URL.
    RIT_MIRROR_IMAGES=1 mirrors every image again. A link that does not load, is not an
    image, or is a video raises ``ValueError`` (Persian message) so the save is refused.
    """
    out: list[str] = []
    mirror_all = mirror_all_enabled()
    for value in urls or []:
        if not isinstance(value, str) or not value.strip():
            continue
        text = value.strip()
        if not is_remote_url(text):
            out.append(text)
            continue
        from app.services.link_check import is_video_link
        if is_video_link(text):
            raise ValueError("لینک ویدیو ذخیره نمی‌شود؛ برای گالری فقط تصویر بفرست.")
        is_cover = not out
        if is_cover or mirror_all:
            local = mirror_url(text)
            if not is_mirror_path(local):
                raise ValueError("لینک تصویر معتبر نیست یا تصویر واقعی نیست؛ لینک مستقیم تصویر بده.")
            out.append(local)
        else:
            if not validate_remote_image(text):
                raise ValueError("لینک تصویر معتبر نیست یا تصویر واقعی نیست؛ لینک مستقیم تصویر بده.")
            out.append(text)
    return out


def mirror_optional(url) -> str:
    """One optional URL: an empty value stays empty.

    Release 106: a remote URL is kept as it is unless RIT_MIRROR_IMAGES=1 is set (the old
    behaviour copied it onto this server).
    """
    if not isinstance(url, str):
        return ""
    value = url.strip()
    if not value:
        return ""
    if not mirror_all_enabled():
        return value
    return mirror_url(value)


def _local_file(path_value: str) -> Path | None:
    if not is_mirror_path(path_value):
        return None
    name = path_value[len(MIRROR_URL_PREFIX):]
    if not _SAFE_NAME.match(name):
        return None
    return mirror_dir() / name


def _collect_mirror_paths(value, keep: set[str]) -> None:
    """Add every /data/uploads/mirrored/ path found anywhere inside a JSON value."""
    if isinstance(value, str):
        if is_mirror_path(value):
            keep.add(value)
        return
    if isinstance(value, list):
        for item in value:
            _collect_mirror_paths(item, keep)
        return
    if isinstance(value, dict):
        for item in value.values():
            _collect_mirror_paths(item, keep)


def referenced_mirror_paths(db: Session) -> set[str]:
    """Every mirrored path a listing, brand logo or background still points at."""
    from app.models import Company, ContentSubmission, DownloadListing, SiteContentVersion, SourceSite

    keep: set[str] = set()
    try:
        for (images, appearance) in db.query(DownloadListing.images, DownloadListing.pro_appearance).all():
            for value in images or []:
                if is_mirror_path(value):
                    keep.add(value)
            # Release 78: a Pro listing's background image is kept like its cover.
            if isinstance(appearance, dict) and is_mirror_path(appearance.get("background_image")):
                keep.add(appearance["background_image"])
        # Release 75: a mirrored company/source logo (and the legacy logo copied onto a
        # listing) is kept like a mirrored cover, so one save never deletes another's file.
        for (logo,) in db.query(Company.logo).all():
            if is_mirror_path(logo):
                keep.add(logo)
        for (logo,) in db.query(SourceSite.logo).all():
            if is_mirror_path(logo):
                keep.add(logo)
        for (logo, companies) in db.query(DownloadListing.source_site_logo, DownloadListing.companies).all():
            if is_mirror_path(logo):
                keep.add(logo)
            for item in companies or []:
                if isinstance(item, dict) and is_mirror_path(item.get("logo")):
                    keep.add(item["logo"])
        for (content,) in db.query(SiteContentVersion.content).all():
            _collect_mirror_paths(content, keep)
        # Release 92: pending submission images are mirrored too, so keep them while referenced.
        for (images,) in db.query(ContentSubmission.images).all():
            _collect_mirror_paths(images, keep)
        # Release 81: mirrored profile / group appearance pictures stay while referenced.
        from app.models import UploadGroup, User
        for (appearance, steam_avatar, google_avatar, github_avatar) in db.query(
                User.profile_appearance, User.steam_avatar_url,
                User.google_avatar_url, User.github_avatar_url).all():
            _collect_mirror_paths(appearance, keep)
            for avatar in (steam_avatar, google_avatar, github_avatar):
                if is_mirror_path(avatar):
                    keep.add(avatar)
        for (appearance,) in db.query(UploadGroup.profile_appearance).all():
            _collect_mirror_paths(appearance, keep)
    except Exception:
        # A read problem must never fail a save; the sweep simply does nothing this time.
        return set()
    return keep


def cleanup_unreferenced(db: Session, extra_keep=()) -> list[str]:
    """Delete mirrored files no listing, brand logo or background references any more."""
    keep = referenced_mirror_paths(db) | {p for p in extra_keep if is_mirror_path(p)}
    removed: list[str] = []
    root = mirror_dir()
    if not root.exists():
        return removed
    for entry in root.iterdir():
        if not entry.is_file():
            continue
        path_value = f"{MIRROR_URL_PREFIX}{entry.name}"
        if path_value in keep:
            continue
        try:
            entry.unlink()
            removed.append(path_value)
        except OSError:
            continue
    return removed


def release_unused(db: Session, previous_values) -> list[str]:
    """After an edit, delete any mirrored file the old values used and nothing uses now."""
    candidates = {value for value in (previous_values or []) if is_mirror_path(value)}
    if not candidates:
        return []
    keep = referenced_mirror_paths(db)
    removed: list[str] = []
    for value in candidates:
        if value in keep:
            continue
        target = _local_file(value)
        if target and target.exists():
            try:
                target.unlink()
                removed.append(value)
            except OSError:
                continue
    return removed


# Release 92: keys in a stored JSON object whose string value is an image address.
IMAGE_FIELD_KEYS = frozenset({
    "logo", "image", "image_url", "images", "avatar", "banner",
    "background_image", "trust_badge_image", "cover", "cover_url", "icon", "poster",
})


class _MirrorScan:
    """One scan's counters and URL cache, so a repeated URL is downloaded only once."""

    def __init__(self, mirror_fn):
        self.mirror_fn = mirror_fn
        self.cache: dict[str, str | None] = {}
        self.found = 0          # external http(s) image addresses seen
        self.mirrored = 0       # values rewritten to a local WebP path
        self.failed = 0         # downloads that failed; the original URL stayed
        self.fields = 0         # stored fields changed

    def visit(self, value, key):
        if not isinstance(value, str) or key not in IMAGE_FIELD_KEYS:
            return value
        text = value.strip()
        if not is_remote_url(text):
            return value
        self.found += 1
        if text in self.cache:
            local = self.cache[text]
        else:
            local = None
            try:
                result = self.mirror_fn(text)
                if isinstance(result, str) and result.strip() != text and is_mirror_path(result.strip()):
                    local = result.strip()
            except Exception:
                local = None
            self.cache[text] = local
        if not local:
            self.failed += 1
            return value
        self.mirrored += 1
        self.fields += 1
        return local


def _mirror_tree(value, key, scan: _MirrorScan):
    """Walk a stored JSON value and mirror every external image address inside it."""
    if isinstance(value, str):
        return scan.visit(value, key)
    if isinstance(value, list):
        return [_mirror_tree(item, key, scan) for item in value]
    if isinstance(value, dict):
        return {name: _mirror_tree(item, name, scan) for name, item in value.items()}
    return value


def mirror_external_images(db: Session, *, mirror=None) -> dict:
    """Mirror every external image the database still points at onto this server as WebP.

    Covers: listing cover/gallery images, legacy source logos and company logos, company
    and source-site logos, site content (brand logo, trust badge, background, ad pictures),
    pending submission images, user avatars/banners (including linked Steam/Google/GitHub
    avatars) and upload-group logos/banners. A value is touched only when it is a full
    http(s) URL; local paths pass through. Each download goes through the same
    ``mirror_url`` used on save (8 s timeout, 8 MB cap, Pillow type check, WebP into
    ``/data/uploads/mirrored/``); a failed download keeps the original URL. Running it
    twice changes nothing the second time. Returns the counts, JSON-serialisable.
    """
    from app.models import (Company, ContentSubmission, DownloadListing, SiteContentVersion,
                            SourceSite, UploadGroup, User)

    scan = _MirrorScan(mirror or mirror_url)
    rows_changed = 0
    cover_only = not mirror_all_enabled()
    if cover_only:
        # Release 106: the bulk pass mirrors only each listing's main cover (images[0]);
        # gallery images, logos, avatars and backgrounds keep their remote URLs.
        try:
            for row in db.query(DownloadListing).all():
                images = list(row.images or [])
                if not images or not isinstance(images[0], str):
                    continue
                first = images[0].strip()
                if not is_remote_url(first):
                    continue
                new_first = scan.visit(first, "images")
                if new_first != images[0]:
                    images[0] = new_first
                    row.images = images
                    rows_changed += 1
            if rows_changed:
                db.commit()
        except Exception:
            db.rollback()
            raise
        return {
            "external_found": scan.found,
            "mirrored": scan.mirrored,
            "failed": scan.failed,
            "fields_updated": scan.fields,
            "rows_updated": rows_changed,
            "unique_urls": len(scan.cache),
            "unique_mirrored": sum(1 for value in scan.cache.values() if value),
        }

    def apply(model, specs):
        nonlocal rows_changed
        changed = 0
        for row in db.query(model).all():
            row_changed = False
            for attr, key in specs:
                old = getattr(row, attr, None)
                if old is None:
                    continue
                new = _mirror_tree(old, key, scan)
                if new != old:
                    setattr(row, attr, new)
                    row_changed = True
            if row_changed:
                changed += 1
        if changed:
            db.commit()
            rows_changed += changed
        return changed

    try:
        apply(DownloadListing, (
            ("images", "images"),
            ("source_site_logo", "logo"),
            ("companies", None),
            ("pro_appearance", None),
        ))
        apply(Company, (("logo", "logo"),))
        apply(SourceSite, (("logo", "logo"),))
        apply(SiteContentVersion, (("content", None),))
        apply(ContentSubmission, (("images", "images"),))
        apply(User, (
            ("profile_appearance", None),
            ("steam_avatar_url", "avatar"),
            ("google_avatar_url", "avatar"),
            ("github_avatar_url", "avatar"),
        ))
        apply(UploadGroup, (("profile_appearance", None),))
    except Exception:
        db.rollback()
        raise

    return {
        "external_found": scan.found,
        "mirrored": scan.mirrored,
        "failed": scan.failed,
        "fields_updated": scan.fields,
        "rows_updated": rows_changed,
        "unique_urls": len(scan.cache),
        "unique_mirrored": sum(1 for value in scan.cache.values() if value),
    }
