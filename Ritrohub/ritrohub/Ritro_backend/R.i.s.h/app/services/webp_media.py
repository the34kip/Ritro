"""Release 49 — every image the panel saves is stored as WebP.

The owner's ask: when a picture is uploaded or an external picture is mirrored, it lands on
the server as WebP so the site stays light and the database only ever points at a small file.
One helper for every save path (listing upload, image mirror, media gallery, brand logo,
trust badge and page background):

* PNG, JPEG and still WebP sources become WebP (Pillow, quality 82, method 6);
* alpha is kept (RGBA stays RGBA, palette transparency becomes RGBA);
* an animated GIF stays a GIF exactly as uploaded (re-encoding could drop frames);
* an SVG is not an image Pillow can open and is handled by the caller as it was before;
* a file Pillow cannot open raises ``ImageConvertError`` so each route can reject or skip it.

The maintenance sweep in ``api/media.py`` (POST /api/admin/media/webp-all) and the standalone
``scripts/convert_uploads_webp.py`` share the same conversion and the same DB-reference
rewrite so the one-off run and the endpoint always agree.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

WEBP_QUALITY = 70
WEBP_METHOD = 6
# Release 101: the owner asked to lower storage use — smaller pictures, same look.
# Longest side each kind of picture is resized down to before it is stored as WebP.
COVER_MAX_SIDE = 512
GALLERY_MAX_SIDE = 1280
AVATAR_MAX_SIDE = 256
BANNER_MAX_SIDE = 1024
BRAND_MAX_SIDE = 512
BACKGROUND_MAX_SIDE = 1600
DEFAULT_MAX_SIDE = GALLERY_MAX_SIDE
# Directories under data/uploads the sweep walks (release 49).
UPLOAD_SUBDIRS = ("listings", "brand", "gallery", "mirrored", "bg", "profiles", "groups", "promos")
# Source extensions the sweep converts; the originals stay on disk so old references work.
CONVERT_EXTENSIONS = (".png", ".jpg", ".jpeg")


class ImageConvertError(ValueError):
    """Pillow could not open (or could not encode) these bytes as an image."""


@dataclass
class ConvertedImage:
    data: bytes
    extension: str          # "webp" or "gif" (animated GIF kept)
    width: int
    height: int
    animated: bool = False
    kept_original: bool = False


def image_size(raw: bytes) -> tuple[int, int]:
    """Verify the bytes are an image Pillow can open and return its (width, height)."""
    try:
        with Image.open(BytesIO(raw)) as probe:
            probe.verify()
        with Image.open(BytesIO(raw)) as source:
            return source.size
    except (UnidentifiedImageError, OSError, ValueError):
        raise ImageConvertError("invalid image") from None


def to_webp(raw: bytes, *, max_side: int | None = DEFAULT_MAX_SIDE,
            quality: int = WEBP_QUALITY, method: int = WEBP_METHOD) -> ConvertedImage:
    """Convert image bytes to WebP, keeping alpha; animated GIFs stay GIF.

    Release 101: defaults to WebP quality 70 and at most ``DEFAULT_MAX_SIDE`` (1280) on the
    longest side; callers pass a smaller cap for covers, avatars and logos.
    Raises ``ImageConvertError`` when Pillow cannot open the file.
    """
    if not raw:
        raise ImageConvertError("empty image")
    try:
        with Image.open(BytesIO(raw)) as probe:
            source_format = (probe.format or "").upper()
            animated = bool(getattr(probe, "is_animated", False))
            width, height = probe.size
    except (UnidentifiedImageError, OSError, ValueError):
        raise ImageConvertError("invalid image") from None

    # Animated GIFs are kept exactly as uploaded: a static conversion would drop the frames.
    if source_format == "GIF" and animated:
        return ConvertedImage(raw, "gif", width, height, animated=True, kept_original=True)
    # An animated WebP is kept as it is for the same reason (still WebP already).
    if source_format == "WEBP" and animated:
        return ConvertedImage(raw, "webp", width, height, animated=True, kept_original=True)

    try:
        with Image.open(BytesIO(raw)) as source:
            source.load()
            has_alpha = (
                source.mode in ("RGBA", "LA", "PA")
                or (source.mode == "P" and "transparency" in source.info)
            )
            image = source.convert("RGBA" if has_alpha else "RGB")
            if max_side:
                image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            out = BytesIO()
            image.save(out, format="WEBP", quality=quality, method=method)
            data = out.getvalue()
            out_width, out_height = image.size
            image.close()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ImageConvertError("invalid image") from None
    if not data:
        raise ImageConvertError("empty conversion")
    return ConvertedImage(data, "webp", out_width, out_height, animated=False, kept_original=False)


def webp_path_for(path: Path) -> Path:
    return path.with_suffix(".webp")


def convert_file_to_webp(path: Path, *, max_side: int | None = DEFAULT_MAX_SIDE) -> dict:
    """Convert one png/jpg file next to itself; the original stays where it is.

    Returns {ok, source, target, converted, skipped, before, after, saved}. A file Pillow
    cannot open is skipped (skipped=True, reason) and never breaks the walk.
    """
    result = {
        "ok": False, "source": str(path), "target": "", "converted": False,
        "skipped": False, "reason": "", "before": 0, "after": 0, "saved": 0,
    }
    try:
        before = path.stat().st_size
    except OSError:
        result["skipped"] = True
        result["reason"] = "missing"
        return result
    result["before"] = before
    try:
        raw = path.read_bytes()
    except OSError:
        result["skipped"] = True
        result["reason"] = "unreadable"
        return result
    try:
        converted = to_webp(raw, max_side=max_side)
    except ImageConvertError:
        result["skipped"] = True
        result["reason"] = "not an image Pillow can open"
        return result
    if converted.extension != "webp":
        # An animated GIF under a .png name is not something we rename; leave it alone.
        result["skipped"] = True
        result["reason"] = f"kept as {converted.extension}"
        return result
    target = webp_path_for(path)
    try:
        target.write_bytes(converted.data)
    except OSError:
        result["skipped"] = True
        result["reason"] = "write failed"
        return result
    after = target.stat().st_size
    result.update({
        "ok": True, "target": str(target), "converted": True,
        "after": after, "saved": max(0, before - after),
    })
    return result


def uploads_root() -> Path:
    return Path(os.getenv("FRONTEND_DIR") or "/app/site") / "data" / "uploads"


def rewrite_value(value, mapping: dict[str, str]):
    """Replace exact /data/uploads paths in a JSON-ish value; return (new, changed_count)."""
    if isinstance(value, str):
        replacement = mapping.get(value)
        if replacement and replacement != value:
            return replacement, 1
        return value, 0
    if isinstance(value, list):
        total = 0
        out = []
        for item in value:
            new_item, changed = rewrite_value(item, mapping)
            out.append(new_item)
            total += changed
        return out, total
    if isinstance(value, dict):
        total = 0
        out = {}
        for key, item in value.items():
            new_item, changed = rewrite_value(item, mapping)
            out[key] = new_item
            total += changed
        return out, total
    return value, 0


def convert_uploads_and_rewrite_db(db, *, subdirs=UPLOAD_SUBDIRS) -> dict:
    """Walk data/uploads, convert png/jpg to .webp and point DB references at the .webp.

    Every converted file keeps its original next to the new .webp, so a reference in an
    older cache or a shared link still resolves until the sweep rewrites the database.
    Returns counts: converted, skipped, failed, before_bytes, after_bytes, saved_bytes,
    updated_references, by_dir.
    """
    from app.models import Company, ContentSubmission, DownloadListing, SiteContentVersion, SourceSite

    root = uploads_root()
    mapping: dict[str, str] = {}
    stats = {
        "converted": 0, "skipped": 0, "failed": 0,
        "before_bytes": 0, "after_bytes": 0, "saved_bytes": 0,
        "updated_references": 0,
        "by_dir": {name: {"converted": 0, "skipped": 0} for name in subdirs},
    }
    for subdir in subdirs:
        folder = root / subdir
        stats["by_dir"].setdefault(subdir, {"converted": 0, "skipped": 0})
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() not in CONVERT_EXTENSIONS:
                continue
            outcome = convert_file_to_webp(path)
            stats["before_bytes"] += outcome["before"]
            if outcome["converted"]:
                stats["converted"] += 1
                stats["by_dir"][subdir]["converted"] += 1
                stats["after_bytes"] += outcome["after"]
                stats["saved_bytes"] += outcome["saved"]
                old_public = f"/data/uploads/{subdir}/{path.name}"
                new_public = f"/data/uploads/{subdir}/{webp_path_for(path).name}"
                mapping[old_public] = new_public
            elif outcome["skipped"]:
                stats["skipped"] += 1
                stats["by_dir"][subdir]["skipped"] += 1
            else:
                stats["failed"] += 1

    if not mapping:
        return stats

    def _apply(model, fields):
        changed_total = 0
        for row in db.query(model).all():
            for field in fields:
                value = getattr(row, field, None)
                if value is None:
                    continue
                new_value, changed = rewrite_value(value, mapping)
                if changed:
                    setattr(row, field, new_value)
                    changed_total += changed
        return changed_total

    updated = 0
    try:
        updated += _apply(DownloadListing, ("images", "source_site_logo", "companies"))
        updated += _apply(Company, ("logo",))
        updated += _apply(SourceSite, ("logo",))
        updated += _apply(ContentSubmission, ("images",))
        updated += _apply(SiteContentVersion, ("content",))
        if updated:
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()
        raise
    stats["updated_references"] = updated
    stats["mapping"] = mapping
    return stats
