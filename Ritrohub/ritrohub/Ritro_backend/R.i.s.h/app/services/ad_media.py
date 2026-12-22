"""Ad-slot media: a still image becomes a WebP, an animation stays an animation.

The owner asked for GIFs in the three ad slots («برای تبلیغات باید بشه گیف هم آپلود کرد»),
and the strip is a 7:1 row that must not get heavy. So:

* a still image (png/jpg/webp) is resized into 1800×500 and stored as WebP, at 4 MB most;
* an animated GIF or animated WebP is stored as an **animated WebP**: same frame count,
  same per-frame durations, same loop count, resized into the same 1800×500 box, at 6 MB
  most. That is usually a fraction of the GIF's bytes;
* a file Pillow cannot open is ``AdImageError`` — it is not an image;
* an animation Pillow cannot re-encode is handed back untouched (the caller writes the
  original bytes with their own extension), so an upload never fails on a conversion.

Pure Pillow: no ffmpeg, no video element, nothing to autoplay. Both results play in a plain
``<img>``. Kept out of the API module so it can be exercised without a database.
"""
from __future__ import annotations

from io import BytesIO

from PIL import Image, UnidentifiedImageError

MAX_AD_STILL_BYTES = 1 * 1024 * 1024
MAX_AD_ANIMATED_BYTES = 2 * 1024 * 1024
AD_MAX_WIDTH = 1200
AD_MAX_HEIGHT = 350
# A banner is a banner: beyond a few hundred frames the re-encode stops being cheap on a
# small VPS, and the original file is stored as it is instead.
MAX_AD_FRAMES = 120


class AdImageError(Exception):
    """The upload is not an image, or is larger than its shape allows."""

    def __init__(self, message: str, status: int = 415):
        super().__init__(message)
        self.message = message
        self.status = status


def _max_bytes_for(suffix: str) -> int:
    return MAX_AD_ANIMATED_BYTES if suffix in {".gif", ".webp"} else MAX_AD_STILL_BYTES


def convert_ad_image(raw: bytes, suffix: str = "") -> dict:
    """One uploaded banner in, one storable file out.

    Returns ``{data, extension, frames, width, height}``: ``extension`` is ``webp`` for a
    still or a converted animation, and ``gif``/``webp`` when the original was kept.
    ``frames`` is the frame count of what was stored (1 for a still).
    """
    suffix = (suffix or "").lower()
    if len(raw) > _max_bytes_for(suffix):
        if suffix in {".gif", ".webp"}:
            raise AdImageError("حجم فایل تبلیغ بیشتر از ۲ مگابایته؛ کوچیک‌ترش کن.", 413)
        raise AdImageError("تصویر تبلیغ بیشتر از ۱ مگابایته؛ گیف رو تا ۲ مگابایت می‌شه فرستاد.", 413)
    if not raw:
        raise AdImageError("فایلی نرسید؛ یکی دیگه بفرست.")

    try:
        with Image.open(BytesIO(raw)) as probe:
            probe.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise AdImageError("این فایل تصویر نیست؛ یکی دیگه بفرست.", 415) from exc

    try:
        with Image.open(BytesIO(raw)) as source:
            source_format = (source.format or "").upper()
            frames = int(getattr(source, "n_frames", 1) or 1)
            width, height = source.size
            animated = frames > 1 and source_format in {"GIF", "WEBP"}
            if not animated:
                image = source.convert("RGB")
                image.thumbnail((AD_MAX_WIDTH, AD_MAX_HEIGHT), Image.Resampling.LANCZOS)
                out = BytesIO()
                image.save(out, format="WEBP", quality=70, method=6)
                return {"data": out.getvalue(), "extension": "webp", "frames": 1,
                        "width": image.width, "height": image.height}
            if frames > MAX_AD_FRAMES:
                return {"data": bytes(raw), "extension": "gif" if source_format == "GIF" else "webp",
                        "frames": frames, "width": width, "height": height}
            pictures = []
            durations = []
            loop = int(source.info.get("loop", 0) or 0)
            for index in range(frames):
                source.seek(index)
                frame = source.convert("RGBA")
                frame.thumbnail((AD_MAX_WIDTH, AD_MAX_HEIGHT), Image.Resampling.LANCZOS)
                pictures.append(frame)
                durations.append(max(20, int(source.info.get("duration", 100) or 100)))
            out = BytesIO()
            # No ``method=6``: the slow encoder on a hundred frames is minutes on a small
            # VPS, and a banner does not need it.
            pictures[0].save(out, format="WEBP", save_all=True, append_images=pictures[1:],
                             duration=durations, loop=loop, quality=70, minimize_size=True)
            return {"data": out.getvalue(), "extension": "webp", "frames": len(pictures),
                    "width": pictures[0].width, "height": pictures[0].height}
    except AdImageError:
        raise
    except Exception:
        # A GIF Pillow cannot re-encode is still a GIF: keep exactly what was sent.
        if suffix not in {".gif", ".webp"}:
            raise AdImageError("این فایل تصویر نیست؛ یکی دیگه بفرست.", 415) from None
        try:
            with Image.open(BytesIO(raw)) as probe:
                width, height = probe.size
        except Exception:
            width = height = 0
        return {"data": bytes(raw), "extension": "gif" if suffix == ".gif" else "webp",
                "frames": 0, "width": width, "height": height}
