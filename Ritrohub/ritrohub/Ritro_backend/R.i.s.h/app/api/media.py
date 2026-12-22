"""The panel's media gallery (release33).

A small library of pictures an admin uploads once and then links anywhere: into a listing's
image field, an ad, a guide. One file per upload, stored under
``frontend/data/uploads/gallery/<hash>.<ext>`` and reachable at
``/data/uploads/gallery/<hash>.<ext>`` — the same public path the listing images and the
brand logo already use, so a URL copied from this page can be pasted as it is.

Rules, all asked here on the server:

* png, jpg/jpeg, webp or gif only, each file at most 5 MB, and the bytes must really be an
  image of that type (the magic number decides the extension, Pillow verifies the file);
* the stored name is a hash of the file's own bytes, so uploading the same picture twice
  keeps one file instead of two;
* only an account with ``manage_ads`` (admin and owner by default) may list, add or delete,
  the same capability the site-content and ad screens ask.

Nothing is written to the database: the folder is the gallery, so a file deleted on the
server simply stops being listed.
"""
from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.api.deps import admin_user, require_capability
from app.db.session import get_db
from app.models import User

router = APIRouter(prefix="/api/admin/media", tags=["admin media"])

# The cap the panel shows beside the upload button, and the file types it accepts.
MAX_BYTES = 1 * 1024 * 1024
MAX_PIXELS = 16_000_000
EXTENSIONS = ("png", "jpg", "webp", "gif")
# A name that came from here and nowhere else: a hex digest and one known extension. The
# delete route refuses anything else, so a request can never reach outside the folder.
NAME_RE = re.compile(r"^[0-9a-f]{8,64}\.(?:png|jpg|webp|gif)$")


def _root() -> Path:
    root = Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads" / "gallery"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sniff(raw: bytes) -> str:
    """The real image type of these bytes, from its magic number (never the file name)."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return ""


def _dimensions(raw: bytes) -> tuple[int, int]:
    """Verify the file really is an image and read its size; a broken file is refused."""
    try:
        with Image.open(BytesIO(raw)) as probe:
            probe.verify()
        with Image.open(BytesIO(raw)) as source:
            width, height = source.size
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status_code=415, detail="فایل تصویر معتبر نیست.") from None
    if width * height > MAX_PIXELS:
        raise HTTPException(status_code=413, detail="ابعاد تصویر بیش از حد بزرگ است.")
    return width, height


def _size_label(value: int) -> str:
    if value >= 1024 * 1024:
        return f"{value / (1024 * 1024):.1f} MB"
    return f"{max(1, round(value / 1024))} KB"


def _item(path: Path) -> dict:
    stat = path.stat()
    width = height = 0
    try:
        with Image.open(path) as probe:
            width, height = probe.size
    except (UnidentifiedImageError, OSError, ValueError):
        pass
    created = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    return {
        "name": path.name,
        "url": f"/data/uploads/gallery/{path.name}",
        "bytes": stat.st_size,
        "size_label": _size_label(stat.st_size),
        "width": width,
        "height": height,
        "created_at": created.isoformat(),
    }


@router.get("")
def list_media(_: User = Depends(require_capability("manage_ads"))):
    """Every picture in the gallery, newest first, with what a card needs to draw it."""
    root = _root()
    files = [row for row in root.iterdir() if row.is_file() and NAME_RE.match(row.name)]
    files.sort(key=lambda row: row.stat().st_mtime, reverse=True)
    return {
        "items": [_item(row) for row in files],
        "max_bytes": MAX_BYTES,
        "extensions": list(EXTENSIONS),
        "count": len(files),
    }


@router.post("")
async def upload_media(file: UploadFile = File(...),
                       actor: User = Depends(require_capability("manage_ads"))):
    """Store one image and return its link; the same bytes twice keep one file."""
    raw = await file.read(MAX_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="فایل خالی است.")
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="حجم هر تصویر باید حداکثر ۱ مگابایت باشد.")
    extension = _sniff(raw)
    if not extension:
        raise HTTPException(status_code=415, detail="فقط png، jpg، webp یا gif پذیرفته می‌شود.")
    _dimensions(raw)
    # Release 49: the stored file is WebP (quality 82, method 6, alpha kept);
    # an animated GIF stays a GIF; a file Pillow cannot open is refused above.
    from app.services import webp_media
    try:
        converted = webp_media.to_webp(raw)
    except webp_media.ImageConvertError:
        raise HTTPException(status_code=415, detail="فایل تصویر معتبر نیست.") from None
    root = _root()
    name = f"{hashlib.sha256(converted.data).hexdigest()[:20]}.{converted.extension}"
    target = root / name
    if not target.exists():
        target.write_bytes(converted.data)
    payload = _item(target)
    payload.update({"ok": True, "width": converted.width, "height": converted.height,
                    "bytes": len(converted.data)})
    return payload


@router.delete("/{name}")
def delete_media(name: str, _: User = Depends(require_capability("manage_ads"))):
    """Remove one picture from the gallery. Anything not stored here is refused, not found."""
    if not NAME_RE.match(name or ""):
        raise HTTPException(status_code=400, detail="نام فایل معتبر نیست.")
    target = _root() / name
    if not target.is_file():
        raise HTTPException(status_code=404, detail="این فایل در گالری نیست.")
    target.unlink()
    return {"ok": True, "removed": name}


@router.post("/orphans/cleanup")
def cleanup_orphans(dry_run: bool = True, min_age_hours: float = 24.0,
                    _: User = Depends(require_capability("manage_ads")),
                    db: Session = Depends(get_db)):
    """Release 101: delete stored uploads and temp files no DB record references.

    Walks data/uploads (listings, brand, gallery, mirrored, bg, profiles, groups, promos,
    ads) and the tmp folders; a file referenced anywhere in the database is always kept,
    and a file younger than ``min_age_hours`` (default 24h) is left alone. ``dry_run=true``
    (the default) only reports what would be removed, so the panel previews first and
    confirms with ``dry_run=false``.
    """
    from app.services import orphan_files

    hours = max(0.0, min(float(min_age_hours if min_age_hours is not None else 24.0), 24.0 * 30))
    stats = orphan_files.cleanup_orphan_files(db, dry_run=bool(dry_run), min_age_hours=hours)
    return {"ok": True, **stats}


@router.post("/mirrored/cleanup")
def cleanup_mirrored(actor: User = Depends(require_capability("manage_ads")),
                     db: Session = Depends(get_db)):
    """Sweep /data/uploads/mirrored and delete files nothing references any more.

    Release 46: an external listing image, brand logo or background is copied onto this
    server (``app/services/image_mirror.py``). A listing edit already releases the paths it
    drops; this is the manual sweep for files left behind by older saves, with the same
    rule — a file still used by any listing, the brand logo or the background stays.
    """
    from app.services import image_mirror

    removed = image_mirror.cleanup_unreferenced(db)
    return {"ok": True, "removed": len(removed), "files": removed}


@router.post("/webp-all")
def convert_all_uploads(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    """One-off sweep (release 49): convert every png/jpg under data/uploads to WebP.

    Owner/admin only. Walks listings, brand, gallery, mirrored and bg; each png/jpg gets a
    .webp next to it (the original stays, so old links keep working), and every database
    reference to a converted file — listing images, company/source logos, submission images,
    site-content brand logo, background and trust badge — is rewritten to the .webp path.
    Reports counts: converted, skipped (not an image Pillow can open), failed, bytes saved
    and how many stored references were updated.
    """
    from app.services import webp_media

    stats = webp_media.convert_uploads_and_rewrite_db(db)
    stats.pop("mapping", None)
    return {"ok": True, **stats}


@router.post("/mirror-external")
def mirror_external_images(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    """One-off sweep (release 92): mirror every external image URL in the database.

    Owner/admin only. Scans listing covers/galleries, company and source logos, site
    content (brand logo, trust badge, background, ads), submission images, user avatars
    and group logos/banners; each http(s) image is downloaded once (8 s timeout, 8 MB cap,
    Pillow check), stored as WebP under /data/uploads/mirrored/ and the field is pointed
    at it. Safe to run again: local paths are skipped. Reports the counts.
    """
    from app.services import image_mirror

    stats = image_mirror.mirror_external_images(db)
    return {"ok": True, **stats}
