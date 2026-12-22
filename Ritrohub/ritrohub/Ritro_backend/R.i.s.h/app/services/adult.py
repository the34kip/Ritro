"""Release 102 — the 18+ content flag of a listing.

The owner's ask: listings whose images look adult (a +18 game, say Cyberpunk) are tagged,
their cards and hero draw a blurred placeholder with a «محتوای +۱۸» badge, and the picture
only shows when the visitor asks for it; the whole adult display is off by default and is
switched on from a small setting in the account page.

The heuristic here is deliberately plain and local: no network, no model, only Pillow.
Every image (cover first, then the gallery, at most six) is downscaled to a 64-pixel
thumbnail and its pixels are checked with a standard skin-tone chroma rule (the YCbCr
box plus a saturation floor, so white/black/grey never counts). When at least
``SKIN_RATIO_THRESHOLD`` of the picture is skin-coloured the listing is flagged. A staff
toggle in the panel always wins: an auto flag can be removed and a manual flag is never
overwritten by a later automatic pass (``adult_source = "manual"``).

The functions are pure and importable without the ORM, so the heuristic is tested on
synthetic PNGs without a database (see tests/test_adult_pure.py).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

# A picture where this share of the sampled pixels is skin-coloured is flagged. Kept on the
# cautious side (a portrait-heavy cover flags, a random orange poster does not), because a
# staff toggle is always there to correct a miss or a false positive.
SKIN_RATIO_THRESHOLD = 0.42
SAMPLE_SIDE = 64
MAX_IMAGES = 6
# The package's own frontend folder is where /data and /assets live in this tree.
_PACKAGE_ROOT = Path(__file__).resolve().parents[4] if len(Path(__file__).resolve().parents) > 4 else Path(__file__).resolve().parents[-1]


class AdultImageError(ValueError):
    """The bytes are not an image Pillow can read."""


def is_skin_pixel(r: int, g: int, b: int) -> bool:
    """One RGB pixel against a conservative skin-tone rule (YCbCr box + saturation)."""
    high = max(r, g, b)
    low = min(r, g, b)
    # White, black, grey and near-grey never read as skin, whatever the chroma rounds to.
    if high - low < 16:
        return False
    if r < 60 or r <= g or g < b - 30:
        # Skin is warm: red leads green, and blue is not far above green.
        return False
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    return 77 <= cb <= 127 and 133 <= cr <= 173


def analyze_bytes(raw: bytes, *, threshold: float = SKIN_RATIO_THRESHOLD) -> dict:
    """Skin-colour share of one image's bytes; never raises for a bad picture."""
    if not raw:
        return {"ok": False, "skin_ratio": 0.0, "is_adult": False, "pixels": 0, "error": "empty"}
    try:
        with Image.open(BytesIO(raw)) as source:
            image = source.convert("RGB")
            image.thumbnail((SAMPLE_SIDE, SAMPLE_SIDE))
            pixels = list(image.getdata())
            image.close()
    except (UnidentifiedImageError, OSError, ValueError):
        return {"ok": False, "skin_ratio": 0.0, "is_adult": False, "pixels": 0, "error": "invalid image"}
    total = len(pixels)
    if not total:
        return {"ok": False, "skin_ratio": 0.0, "is_adult": False, "pixels": 0, "error": "empty image"}
    skin = 0
    for r, g, b in pixels:
        if is_skin_pixel(int(r), int(g), int(b)):
            skin += 1
    ratio = round(skin / total, 4)
    return {
        "ok": True,
        "skin_ratio": ratio,
        "is_adult": ratio >= float(threshold),
        "pixels": total,
    }


def site_roots() -> list[Path]:
    """Where stored /data and /assets pictures may live, most specific first."""
    roots = [Path(os.getenv("FRONTEND_DIR") or "/app/site"), _PACKAGE_ROOT / "RitroHUB.ir",
             _PACKAGE_ROOT.parent / "RitroHUB.ir", _PACKAGE_ROOT]
    out: list[Path] = []
    for root in roots:
        try:
            resolved = root.resolve()
        except OSError:
            continue
        if resolved not in out and resolved.exists():
            out.append(resolved)
    return out


def local_path(ref: str, *, roots: list[Path] | None = None) -> Path | None:
    """A stored ``/data/…`` or ``/assets/…`` address as a local file, or None.

    Remote addresses are left alone: the heuristic runs on what is already on this server.
    The resolved file must stay inside one of the known roots, so a crafted path can never
    point outside the site tree.
    """
    text = str(ref or "").strip()
    if not text:
        return None
    text = text.split("?", 1)[0].split("#", 1)[0]
    if "://" in text or ".." in text:
        return None
    relative = text.lstrip("/")
    if not relative:
        return None
    for root in (roots if roots is not None else site_roots()):
        try:
            root_resolved = root.resolve()
            candidate = (root_resolved / relative).resolve()
            candidate.relative_to(root_resolved)
        except (OSError, ValueError):
            continue
        if candidate.is_file():
            return candidate
    return None


def evaluate_listing(row, *, roots: list[Path] | None = None) -> dict:
    """Judge one listing's stored images; returns the best (highest) skin ratio found."""
    images = [str(value).strip() for value in (list(getattr(row, "images", None) or [])) if str(value).strip()]
    if not images:
        return {"ok": True, "checked": 0, "skin_ratio": 0.0, "is_adult": False}
    best = 0.0
    checked = 0
    for ref in images[:MAX_IMAGES]:
        path = local_path(ref, roots=roots)
        if path is None:
            continue
        try:
            result = analyze_bytes(path.read_bytes())
        except OSError:
            continue
        if not result.get("ok"):
            continue
        checked += 1
        ratio = float(result.get("skin_ratio") or 0.0)
        if ratio > best:
            best = ratio
        if result.get("is_adult"):
            return {"ok": True, "checked": checked, "skin_ratio": round(best, 4), "is_adult": True}
    return {"ok": True, "checked": checked, "skin_ratio": round(best, 4),
            "is_adult": best >= SKIN_RATIO_THRESHOLD}


def apply_auto_flag(row, *, now: datetime | None = None, force: bool = False,
                    roots: list[Path] | None = None) -> bool:
    """Run the image heuristic on a listing row and write the result onto it.

    A staff decision (``adult_source == "manual"``) is kept unless ``force`` is passed; a
    listing with no local picture to read keeps whatever flag it has. Returns ``is_adult``.
    """
    source = str(getattr(row, "adult_source", "") or "")
    existing = bool(getattr(row, "is_adult", False))
    if source == "manual" and not force:
        return existing
    result = evaluate_listing(row, roots=roots)
    row.adult_checked_at = now or datetime.now(timezone.utc)
    row.adult_score = float(result.get("skin_ratio") or 0.0)
    if not result.get("checked"):
        if source != "manual":
            row.is_adult = existing
            row.adult_source = source
        return bool(row.is_adult)
    flagged = bool(result.get("is_adult"))
    if source == "manual" and not force:
        flagged = existing
    row.is_adult = flagged
    row.adult_source = "auto" if flagged else ""
    return flagged


def scan(db, *, limit: int = 100, force: bool = False) -> dict:
    """Run the heuristic over listings that were never checked (or all of them with force)."""
    from app.models import DownloadListing

    query = db.query(DownloadListing)
    if not force:
        query = query.filter(DownloadListing.adult_checked_at.is_(None))
    rows = query.order_by(DownloadListing.id.asc()).limit(max(1, min(int(limit or 100), 500))).all()
    checked = 0
    flagged = 0
    images = 0
    for row in rows:
        result = evaluate_listing(row)
        apply_auto_flag(row, force=force)
        checked += 1
        images += int(result.get("checked") or 0)
        if bool(getattr(row, "is_adult", False)):
            flagged += 1
    if checked:
        db.commit()
    remaining = (db.query(DownloadListing)
                   .filter(DownloadListing.adult_checked_at.is_(None)).count())
    return {"checked": checked, "flagged": flagged, "images": images,
            "remaining": int(remaining or 0), "force": bool(force)}
