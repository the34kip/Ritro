"""The social card of a listing: one 1200×630 PNG, drawn on the server (R1-lite23).

The owner's composition, in his own words: «لوگوی ریترو یه گوشه، بعد پایین لوگو اسم بازی و
اطلاعاتش، و یک خط از متن» — the cover as the big block, the Ritro mark in a corner, and
under it the item's name, its one-line meta and exactly one line of the summary.

How it is made:

* the cover is the background, cropped to fill 1200×630 (``ImageOps.fit``); a remote cover
  is fetched with a 5 second timeout and a size cap, and any failure — a dead host, a huge
  file, a file that is not an image — falls back to a plain dark card, never to an error;
* a soft dark scrim grows from the middle down, so white text stays legible over a bright
  cover without a hard band;
* the Ritro mark sits in the top-right corner (the reading start in Persian), and the text
  block is right-aligned under it: the title, the meta line (kind · publisher · version ·
  format · size) and one line of the summary, cut at a word boundary;
* Persian is shaped properly when the Pillow build has Raqm (``libraqm``); without it the
  card still renders, with the Persian text unshaped — a degraded card, never a crash.

The result is cached on disk, keyed by the listing id and its ``updated_at``, so the same
card is drawn once and then served as a file with a long cache header. Because the key
holds the timestamp, an edited listing draws a new card and the old file is dropped.
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import unicodedata
import urllib.request
from pathlib import Path
from threading import Lock

from PIL import Image, ImageDraw, ImageFont, ImageOps, features

from app.services import webp_media

CARD_W, CARD_H = 1200, 630
MAX_COVER_BYTES = 8 * 1024 * 1024
FETCH_TIMEOUT_SECONDS = 5
MARGIN = 56
LOGO_SIZE = 76
CACHE_SECONDS = 604800          # one week

# The package root (…/ritrohub) and the frontend folder (…/RitroHUB.ir) both hold assets:
# the fonts and the logo live in the frontend tree, the cache next to the package.
_PARENTS = Path(__file__).resolve().parents
_PACKAGE_ROOT = _PARENTS[4] if len(_PARENTS) > 4 else _PARENTS[-1]
_FRONTEND_ROOT = Path(os.getenv("FRONTEND_DIR", str(_PACKAGE_ROOT / "RitroHUB.ir")))

_PERSIAN_FONTS = ("static/assets/fonts/Lalezar-Regular.ttf",
                  "assets/fonts/Lalezar-Regular.ttf")
_LATIN_FONTS = ("static/assets/fonts/Redaction10-Bold.ttf",
                "static/assets/fonts/Redaction10-Regular.ttf",
                "assets/fonts/Redaction10-Bold.ttf", "assets/fonts/Redaction10-Regular.ttf")
_LOGO_FILES = ("assets/brand/website/ritrohub-tile-512.png",
               "assets/brand/website/ritro-tile-512.png")
_PERSIAN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_HAS_RAQM = bool(features.check("raqm"))

# Pure-Python fallback shaping for a Pillow build without libraqm. Values are
# (isolated, final, initial, medial); a missing medial form is the same as initial.
_ARABIC_FORMS: dict[str, tuple[str, str, str, str]] = {
    "\u0621": ("\uFE80", "\uFE80", "\uFE80", "\uFE80"),
    "\u0622": ("\uFE81", "\uFE82", "\uFE81", "\uFE82"),
    "\u0623": ("\uFE83", "\uFE84", "\uFE83", "\uFE84"),
    "\u0624": ("\uFE85", "\uFE86", "\uFE85", "\uFE86"),
    "\u0625": ("\uFE87", "\uFE88", "\uFE87", "\uFE88"),
    "\u0626": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),
    "\u0627": ("\uFE8D", "\uFE8E", "\uFE8D", "\uFE8E"),
    "\u0628": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"),
    "\u0629": ("\uFE93", "\uFE94", "\uFE93", "\uFE94"),
    "\u062A": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"),
    "\u062B": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),
    "\u062C": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"),
    "\u062D": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),
    "\u062E": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),
    "\u062F": ("\uFEA9", "\uFEAA", "\uFEA9", "\uFEAA"),
    "\u0630": ("\uFEAB", "\uFEAC", "\uFEAB", "\uFEAC"),
    "\u0631": ("\uFEAD", "\uFEAE", "\uFEAD", "\uFEAE"),
    "\u0632": ("\uFEAF", "\uFEB0", "\uFEAF", "\uFEB0"),
    "\u0633": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"),
    "\u0634": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),
    "\u0635": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"),
    "\u0636": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),
    "\u0637": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"),
    "\u0638": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),
    "\u0639": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"),
    "\u063A": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),
    "\u0641": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"),
    "\u0642": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),
    "\u0643": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"),
    "\u0644": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),
    "\u0645": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"),
    "\u0646": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),
    "\u0647": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),
    "\u0648": ("\uFEED", "\uFEEE", "\uFEED", "\uFEEE"),
    "\u0649": ("\uFEEF", "\uFEF0", "\uFEEF", "\uFEF0"),
    "\u064A": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),
    "\u067E": ("\uFB56", "\uFB57", "\uFB58", "\uFB59"),
    "\u0686": ("\uFB7A", "\uFB7B", "\uFB7C", "\uFB7D"),
    "\u0698": ("\uFB8A", "\uFB8B", "\uFB8A", "\uFB8B"),
    "\u06A9": ("\uFB8E", "\uFB8F", "\uFB90", "\uFB91"),
    "\u06AF": ("\uFB92", "\uFB93", "\uFB94", "\uFB95"),
    "\u06CC": ("\uFBFC", "\uFBFD", "\uFBFE", "\uFBFF"),
}
# Letters that connect to the following letter on their left (dual-joining).
_DUAL_JOINING = set("\u0626\u0628\u062A\u062B\u062C\u062D\u062E\u0633\u0634\u0635\u0636"
                    "\u0637\u0638\u0639\u063A\u0641\u0642\u0643\u0644\u0645\u0646\u0647"
                    "\u064A\u067E\u0686\u06A9\u06AF\u06CC")
_LAM_ALEF = {"\u0622": ("\uFEF5", "\uFEF6"), "\u0623": ("\uFEF7", "\uFEF8"),
             "\u0625": ("\uFEF9", "\uFEFA"), "\u0627": ("\uFEFB", "\uFEFC")}
_COMBINING = re.compile(r"[\u064B-\u065F\u0670\u0610-\u061A]")
_LTR_CHAR = re.compile(r"[A-Za-z0-9\u0660-\u0669\u06F0-\u06F9]")
_LTR_JOIN = set("._-+/:%")


def _shape_letters(text: str) -> list[str]:
    """Shaped clusters (base + its combining marks) in logical order."""
    chars = list(unicodedata.normalize("NFC", str(text or "")))
    clusters: list[tuple[str, str]] = []
    index = 0
    while index < len(chars):
        char = chars[index]
        # Keep combining marks attached to the cluster before them.
        if _COMBINING.match(char) and clusters:
            base, marks = clusters[-1]
            clusters[-1] = (base, marks + char)
            index += 1
            continue
        prev_base = clusters[-1][0] if clusters else ""
        next_char = chars[index + 1] if index + 1 < len(chars) else ""
        join_prev = prev_base in _DUAL_JOINING
        # Lam-alef ligature: two letters become one glyph.
        if char == "\u0644" and next_char in _LAM_ALEF:
            form = _LAM_ALEF[next_char]
            shaped = form[1] if join_prev else form[0]
            clusters.append((shaped, ""))
            index += 2
            continue
        if char in _ARABIC_FORMS:
            forms = _ARABIC_FORMS[char]
            join_next = char in _DUAL_JOINING and next_char in _ARABIC_FORMS
            if join_prev and join_next:
                shaped = forms[3]
            elif join_prev:
                shaped = forms[1]
            elif join_next:
                shaped = forms[2]
            else:
                shaped = forms[0]
            clusters.append((shaped, ""))
        else:
            clusters.append((char, ""))
        index += 1
    return [base + marks for base, marks in clusters]


def _visual_order(clusters: list[str]) -> str:
    """Minimal bidi for a base-RTL line: reverse clusters, keep Latin/digit runs LTR."""
    segments: list[tuple[str, str]] = []
    index = 0
    while index < len(clusters):
        cluster = clusters[index]
        base = cluster[0] if cluster else ""
        if _LTR_CHAR.match(base):
            run = [cluster]
            index += 1
            while index < len(clusters):
                nxt = clusters[index]
                nxt_base = nxt[0] if nxt else ""
                if _LTR_CHAR.match(nxt_base) or (
                        nxt_base in _LTR_JOIN and index + 1 < len(clusters)
                        and clusters[index + 1] and _LTR_CHAR.match(clusters[index + 1][0])):
                    run.append(nxt)
                    index += 1
                else:
                    break
            segments.append(("ltr", "".join(run)))
        else:
            segments.append(("rtl", cluster))
            index += 1
    return "".join(value for _kind, value in reversed(segments))


def _shape_display(text: str) -> str:
    """Shaped, visually ordered text for Pillow without Raqm (drawn left-to-right)."""
    if not text:
        return ""
    return _visual_order(_shape_letters(text))


def _font_has_raqm(font) -> bool:
    return bool(_HAS_RAQM and hasattr(ImageFont, "Layout")
                and getattr(font, "layout_engine", None) == ImageFont.Layout.RAQM)

_lock = Lock()
_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _search_roots() -> list[Path]:
    """Where a stored image or a font may live, most specific first.

    The frontend tree (``RitroHUB.ir``) holds ``/data/uploads``, ``/assets`` and the fonts; the
    package root holds ``storage/covers``; the folder above the package covers a checkout
    where ``storage`` sits beside ``ritrohub`` (the build layout). A missing one is skipped,
    never fatal.
    """
    roots = [_FRONTEND_ROOT, _PACKAGE_ROOT, _PACKAGE_ROOT / "ritrohub" / "RitroHUB.ir",
             _PACKAGE_ROOT.parent]
    seen: list[Path] = []
    for root in roots:
        if root and root.exists() and root not in seen:
            seen.append(root)
    return seen


def _find(relative: str) -> Path | None:
    for root in _search_roots():
        candidate = root / relative
        if candidate.is_file():
            return candidate
    return None


def _font(size: int, *, persian: bool = False) -> ImageFont.ImageFont:
    """The display font at a size, falling back to Pillow's own when the file is missing."""
    names = _PERSIAN_FONTS if persian else _LATIN_FONTS
    for name in names:
        path = _find(name)
        if path is None:
            continue
        key = (str(path), size)
        if key in _font_cache:
            return _font_cache[key]
        font = None
        if _HAS_RAQM and hasattr(ImageFont, "Layout"):
            try:
                font = ImageFont.truetype(str(path), size,
                                          layout_engine=ImageFont.Layout.RAQM)
            except (OSError, ValueError):
                font = None
        if font is None:
            try:
                font = ImageFont.truetype(str(path), size)
            except OSError:
                continue
        _font_cache[key] = font
        return font
    return ImageFont.load_default(size=size)


def _cover_source(row) -> str:
    images = list(getattr(row, "images", []) or [])
    return str(images[0] if images else "").strip()


def _local_file(url: str) -> Path | None:
    """A stored ``/data/…`` or ``/assets/…`` path as a file under one of the known roots."""
    path = url.split("?", 1)[0].split("#", 1)[0]
    if ".." in path:
        return None
    relative = path.lstrip("/")
    if not relative or "://" in relative:
        return None
    for root in _search_roots():
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            continue
        if candidate.is_file():
            return candidate
    return None


def _fetch_remote(url: str) -> bytes | None:
    """At most ``MAX_COVER_BYTES`` of a remote image, with a hard 5 second timeout."""
    if not url.lower().startswith(("http://", "https://")):
        return None
    request = urllib.request.Request(url, headers={"User-Agent": "RitroShareCard/1.0",
                                                   "Accept": "image/*"})
    try:
        with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
            data = response.read(MAX_COVER_BYTES + 1)
    except Exception:                                   # noqa: BLE001 - any failure falls back
        return None
    if not data or len(data) > MAX_COVER_BYTES:
        return None
    return data


def _cover_image(url: str) -> Image.Image | None:
    """The cover as an RGB image, or None so the card falls back to its plain dark look."""
    if not url:
        return None
    data: bytes | None = None
    local = _local_file(url)
    if local is not None:
        try:
            data = local.read_bytes()
        except OSError:
            data = None
    else:
        data = _fetch_remote(url)
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.load()
            source = probe.convert("RGB")
    except Exception:                                   # noqa: BLE001 - not an image, skip it
        return None
    if source.width < 32 or source.height < 32:
        return None
    return ImageOps.fit(source, (CARD_W, CARD_H), Image.Resampling.LANCZOS,
                        centering=(0.5, 0.4))


def _scrim() -> Image.Image:
    """Black, growing from nothing at 32% of the height to 88% at the bottom edge."""
    overlay = Image.new("RGBA", (1, CARD_H), (0, 0, 0, 0))
    pixels = overlay.load()
    start = int(CARD_H * 0.32)
    for y in range(CARD_H):
        if y < start:
            alpha = 0
        else:
            ratio = (y - start) / max(1, CARD_H - start)
            alpha = int(238 * (ratio ** 1.35))
        pixels[0, y] = (7, 7, 8, min(255, alpha))
    return overlay.resize((CARD_W, CARD_H))


def _layout_text(text: str, font, rtl: bool) -> tuple[str, dict]:
    """The string and extra draw kwargs for this font: Raqm if present, else shaping."""
    if not text:
        return "", {}
    if not rtl or not _PERSIAN.search(text):
        return text, {}
    if _font_has_raqm(font):
        return text, {"direction": "rtl", "language": "fa"}
    return _shape_display(text), {}


def _text_width(draw: ImageDraw.ImageDraw, text: str, font, rtl: bool) -> int:
    if not text:
        return 0
    shown, extra = _layout_text(text, font, rtl)
    return int(draw.textlength(shown, font=font, **extra))


def _draw_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font,
               fill, *, rtl: bool, anchor: str) -> None:
    if not text:
        return
    shown, extra = _layout_text(text, font, rtl)
    draw.text(xy, shown, font=font, fill=fill, anchor=anchor, **extra)


def _fit_one_line(draw, text: str, *, size: int, width: int, persian: bool,
                  rtl: bool) -> tuple[str, ImageFont.ImageFont]:
    """The longest prefix of ``text`` that fits ``width``, cut at a word boundary + «…»."""
    text = " ".join(str(text or "").split())
    font = _font(size, persian=persian)
    if _text_width(draw, text, font, rtl) <= width:
        return text, font
    words = text.split(" ")
    while words:
        candidate = " ".join(words) + "…"
        if _text_width(draw, candidate, font, rtl) <= width:
            return candidate, font
        words.pop()
    return "", font


def _wrap_two_lines(draw, text: str, *, size: int, width: int):
    """The title on at most two lines, shrinking the size until it fits, then ellipsis."""
    text = " ".join(str(text or "").split())
    for candidate_size in (size, size - 4, size - 8, size - 12, size - 16):
        font = _font(candidate_size, persian=bool(_PERSIAN.search(text)))
        if _text_width(draw, text, font, True) <= width and _text_width(draw, text, font, True) <= width * 2.1:
            # one line is enough when it fits; otherwise split near the middle
            if _text_width(draw, text, font, True) <= width:
                return [text], font
            words = text.split(" ")
            best = None
            for index in range(1, len(words)):
                first, second = " ".join(words[:index]), " ".join(words[index:])
                if (_text_width(draw, first, font, True) <= width
                        and _text_width(draw, second, font, True) <= width):
                    best = [first, second]
                    break
            if best:
                return best, font
    cut, font = _fit_one_line(draw, text, size=size - 16, width=width,
                              persian=bool(_PERSIAN.search(text)), rtl=True)
    return ([cut] if cut else []), font


def _meta_line(row) -> str:
    """«مود · VALVE · v1.2.3 · RAR · ۲۶ مگابایت» — only the parts that exist."""
    from app.services.downloads import KIND_LABELS_FA

    publisher = ""
    for company in (getattr(row, "companies", None) or []):
        name = str((company or {}).get("name") or "").strip() if isinstance(company, dict) else ""
        if name:
            publisher = name.upper()
            break
    parts = [
        KIND_LABELS_FA.get(getattr(row, "kind", ""), ""),
        publisher,
        str(getattr(row, "version", "") or "").strip(),
        str(getattr(row, "file_format", "") or "").strip(),
        str(getattr(row, "file_size_label", "") or "").strip(),
    ]
    return " · ".join(part for part in parts if part)


def _logo_mark(size: int) -> Image.Image | None:
    for relative in _LOGO_FILES:
        path = _find(relative)
        if path is None:
            continue
        try:
            with Image.open(path) as source:
                mark = source.convert("RGBA")
        except Exception:                               # noqa: BLE001 - a missing logo is fine
            continue
        mark = mark.copy()
        mark.thumbnail((size, size), Image.Resampling.LANCZOS)
        return mark
    return None


def draw_card(row, *, cover_url: str | None = None) -> Image.Image:
    """One card, drawn exactly once per (listing, updated_at) by the caller's cache."""
    cover = _cover_image(_cover_source(row) if cover_url is None else cover_url)
    if cover is None:
        card = Image.new("RGB", (CARD_W, CARD_H), (11, 11, 12))
        # A flat dark card keeps the same composition, so a broken cover changes nothing
        # but the picture behind the text.
        base = Image.new("RGBA", (CARD_W, CARD_H), (11, 11, 12, 255))
        card = base.convert("RGB")
    else:
        card = cover.convert("RGB")
    layer = card.convert("RGBA")
    layer.alpha_composite(_scrim())
    draw = ImageDraw.Draw(layer)

    # The mark in the top-right corner, on a quiet dark square so it reads on any cover.
    mark = _logo_mark(LOGO_SIZE)
    mark_x = CARD_W - MARGIN - LOGO_SIZE
    if mark is not None:
        draw.rounded_rectangle(
            [mark_x - 10, MARGIN - 10, mark_x + LOGO_SIZE + 10, MARGIN + LOGO_SIZE + 10],
            radius=16, fill=(10, 10, 11, 170))
        layer.alpha_composite(mark, (mark_x, MARGIN))
    else:
        draw.rounded_rectangle([mark_x, MARGIN, mark_x + LOGO_SIZE, MARGIN + LOGO_SIZE],
                               radius=16, fill=(10, 10, 11, 170))
        logo_font = _font(44, persian=False)
        _draw_text(draw, (mark_x + LOGO_SIZE // 2, MARGIN + LOGO_SIZE // 2), "R",
                   logo_font, (255, 255, 255, 235), rtl=False, anchor="mm")

    right = CARD_W - MARGIN
    width = right - MARGIN
    bottom = CARD_H - MARGIN

    # One line of the summary, sitting on the bottom edge.
    summary = str(getattr(row, "summary", "") or getattr(row, "description", "") or "").strip()
    summary_text, summary_font = _fit_one_line(draw, summary, size=27, width=width,
                                               persian=True, rtl=True)
    summary_y = bottom
    if summary_text:
        _draw_text(draw, (right, summary_y), summary_text, summary_font,
                   (255, 255, 255, 210), rtl=True, anchor="rs")
        summary_y -= 44

    # The meta line, then the title above it.
    meta = _meta_line(row)
    meta_text, meta_font = _fit_one_line(draw, meta, size=26, width=width,
                                         persian=True, rtl=True)
    meta_y = summary_y - (10 if summary_text else 0)
    if meta_text:
        _draw_text(draw, (right, meta_y), meta_text, meta_font,
                   (255, 255, 255, 176), rtl=True, anchor="rs")
        meta_y -= 44

    title_lines, title_font = _wrap_two_lines(draw, getattr(row, "title", ""),
                                              size=62, width=width)
    y = meta_y - 18
    for line in reversed(title_lines):
        _draw_text(draw, (right, y), line, title_font, (255, 255, 255, 255),
                   rtl=True, anchor="rs")
        y -= int(title_font.size * 1.22) if hasattr(title_font, "size") else 66

    return layer.convert("RGB")


# Release 110: the cards are cached on disk as WebP (the owner's rule: every picture the main
# server keeps is WebP). The .png routes still answer PNG bytes — they decode the cached WebP
# in memory — so crawlers with an og:image .png link keep working. Quality 82 keeps the text
# crisp on the 1200×630 card.
CARD_WEBP_QUALITY = 82
_migrated_dirs: set[str] = set()


def _encode_card_webp(image: Image.Image) -> bytes:
    """Draw result -> PNG bytes in memory -> WebP through the shared webp_media helper."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    converted = webp_media.to_webp(buffer.getvalue(), max_side=CARD_W, quality=CARD_WEBP_QUALITY)
    return converted.data


def _webp_to_png(data: bytes) -> bytes:
    """The cached WebP card as PNG bytes for the /share/*.png routes."""
    with Image.open(io.BytesIO(data)) as source:
        image = source.convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def _migrate_legacy_png(root: Path) -> None:
    """One-time: turn older *.png cache entries into the .webp cache, then drop the PNG."""
    try:
        legacy = list(root.glob("*.png"))
    except OSError:
        return
    for path in legacy:
        try:
            converted = webp_media.to_webp(
                path.read_bytes(), max_side=CARD_W, quality=CARD_WEBP_QUALITY)
            target = path.with_suffix(".webp")
            if not target.exists():
                target.write_bytes(converted.data)
            path.unlink()
        except Exception:  # noqa: BLE001 - one broken cache file never blocks a card
            continue


def cache_dir() -> Path:
    root = Path(os.getenv("SHARE_CARD_DIR", str(_PACKAGE_ROOT / "storage" / "share-cards")))
    root.mkdir(parents=True, exist_ok=True)
    key = str(root)
    if key not in _migrated_dirs:
        _migrated_dirs.add(key)
        _migrate_legacy_png(root)
    return root


def _stamp(row) -> str:
    raw = "|".join(str(value or "") for value in (
        getattr(row, "updated_at", None),
        getattr(row, "published_at", None),
        getattr(row, "last_update_at", None),
        _cover_source(row),
        getattr(row, "title", ""),
        getattr(row, "kind", ""),
        getattr(row, "version", ""),
        getattr(row, "summary", ""),
    ))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def card_path(row) -> Path:
    """The cached WebP file for this exact version of the listing (id + stamp)."""
    return cache_dir() / f"{int(row.id)}-{_stamp(row)}.webp"


def card_webp_bytes(row) -> bytes:
    """The card as WebP bytes, drawing and caching it on the first request only."""
    path = card_path(row)
    if path.is_file() and path.stat().st_size > 0:
        return path.read_bytes()
    with _lock:
        if path.is_file() and path.stat().st_size > 0:
            return path.read_bytes()
        data = _encode_card_webp(draw_card(row))
        path.write_bytes(data)
        # An edited listing draws a new file; the old ones for this id are not needed
        # (the older .png caches from before release 110 go too).
        for pattern in (f"{int(row.id)}-*.webp", f"{int(row.id)}-*.png"):
            for stale in path.parent.glob(pattern):
                if stale.name != path.name:
                    try:
                        stale.unlink()
                    except OSError:
                        pass
    return data


def card_bytes(row) -> bytes:
    """The card as PNG bytes for the .png share routes; the disk cache stays WebP."""
    return _webp_to_png(card_webp_bytes(row))


# ----------------------------------------------------------------- site card (release 48)
#
# Every page that is not a listing names /share/site.png as its og:image. It is drawn the
# same way as a listing card — 1200×630 PNG, background picture, scrim, brand mark — using
# the owner's brand logo and background from the published site content, and it keeps the
# default Ritro mark when either one is missing or unreadable. Cached per content hash.

SITE_CARD_PREFIX = "site-"


def _brand_logo_image(url: str, size: int) -> Image.Image | None:
    """The owner's brand logo as RGBA (local file or remote), or None when unreadable."""
    url = str(url or "").strip()
    if not url:
        return None
    data: bytes | None = None
    local = _local_file(url)
    if local is not None:
        try:
            data = local.read_bytes()
        except OSError:
            data = None
    else:
        data = _fetch_remote(url)
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.load()
            logo = probe.convert("RGBA")
    except Exception:                                   # noqa: BLE001 - an SVG or bad file
        return None
    logo = logo.copy()
    logo.thumbnail((size, size), Image.Resampling.LANCZOS)
    return logo


def draw_site_card(content: dict) -> Image.Image:
    """One 1200×630 site card: background, scrim, brand logo, name, tagline and one line."""
    content = content if isinstance(content, dict) else {}
    brand = content.get("brand") if isinstance(content.get("brand"), dict) else {}
    appearance = content.get("appearance") if isinstance(content.get("appearance"), dict) else {}
    background = str(appearance.get("background_image") or "").strip()
    cover = _cover_image(background) if background else None
    if cover is None:
        layer = Image.new("RGBA", (CARD_W, CARD_H), (11, 11, 12, 255))
    else:
        layer = cover.convert("RGBA")
    layer.alpha_composite(_scrim())
    draw = ImageDraw.Draw(layer)

    mark_size = 132
    mark = _brand_logo_image(str(brand.get("logo") or ""), mark_size)
    if mark is None:
        mark = _logo_mark(mark_size)
    mark_x = CARD_W - MARGIN - mark_size
    mark_y = MARGIN
    draw.rounded_rectangle(
        [mark_x - 12, mark_y - 12, mark_x + mark_size + 12, mark_y + mark_size + 12],
        radius=18, fill=(10, 10, 11, 170))
    if mark is not None:
        layer.alpha_composite(mark, (mark_x + (mark_size - mark.width) // 2,
                                     mark_y + (mark_size - mark.height) // 2))
    else:
        logo_font = _font(64, persian=False)
        _draw_text(draw, (mark_x + mark_size // 2, mark_y + mark_size // 2), "R",
                   logo_font, (242, 240, 234, 235), rtl=False, anchor="mm")

    right = CARD_W - MARGIN
    width = right - MARGIN
    bottom = CARD_H - MARGIN

    line = str(brand.get("description") or "").strip()
    line_text, line_font = _fit_one_line(draw, line, size=28, width=width,
                                         persian=True, rtl=True)
    y = bottom
    if line_text:
        _draw_text(draw, (right, y), line_text, line_font,
                   (242, 240, 234, 200), rtl=True, anchor="rs")
        y -= 46

    tagline = str(brand.get("tagline") or "").strip()
    if tagline and tagline != line:
        tag_text, tag_font = _fit_one_line(draw, tagline, size=34, width=width,
                                           persian=True, rtl=True)
        if tag_text:
            _draw_text(draw, (right, y), tag_text, tag_font,
                       (242, 240, 234, 226), rtl=True, anchor="rs")
            y -= 56

    name = str(brand.get("name") or "").strip() or "Ritrohub"
    if name.lower() == "ritro":
        name = "Ritrohub"
    persian_name = bool(_PERSIAN.search(name))
    name_lines, name_font = _wrap_two_lines(draw, name, size=84, width=width)
    y -= 18
    for text_row in reversed(name_lines):
        _draw_text(draw, (right, y), text_row, name_font,
                   (242, 240, 234, 255), rtl=persian_name, anchor="rs")
        y -= int(name_font.size * 1.22) if hasattr(name_font, "size") else 90

    _draw_text(draw, (MARGIN, bottom), "ritrohub.ir", _font(30, persian=False),
               (242, 240, 234, 165), rtl=False, anchor="ls")
    return layer.convert("RGB")


def _site_stamp(content: dict) -> str:
    brand = content.get("brand") if isinstance(content.get("brand"), dict) else {}
    appearance = content.get("appearance") if isinstance(content.get("appearance"), dict) else {}
    raw = "|".join(str(value or "") for value in (
        brand.get("name"), brand.get("tagline"), brand.get("description"), brand.get("logo"),
        appearance.get("background_image"),
    ))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def site_card_path(content: dict) -> Path:
    return cache_dir() / f"{SITE_CARD_PREFIX}{_site_stamp(content)}.webp"


def site_card_webp_bytes(content: dict) -> bytes:
    """The site card as WebP bytes, drawn and cached on the first request only."""
    path = site_card_path(content)
    if path.is_file() and path.stat().st_size > 0:
        return path.read_bytes()
    with _lock:
        if path.is_file() and path.stat().st_size > 0:
            return path.read_bytes()
        data = _encode_card_webp(draw_site_card(content))
        path.write_bytes(data)
        for pattern in (f"{SITE_CARD_PREFIX}*.webp", f"{SITE_CARD_PREFIX}*.png"):
            for stale in path.parent.glob(pattern):
                if stale.name != path.name:
                    try:
                        stale.unlink()
                    except OSError:
                        pass
    return data


def site_card_bytes(content: dict) -> bytes:
    """The site card as PNG bytes for the .png route; the disk cache stays WebP."""
    return _webp_to_png(site_card_webp_bytes(content))

def to_webp(png_bytes: bytes, quality: int = CARD_WEBP_QUALITY) -> bytes:
    """PNG card bytes -> WebP (kept for callers on the old API; the cache is WebP now)."""
    try:
        converted = webp_media.to_webp(png_bytes, max_side=CARD_W, quality=quality)
        return converted.data
    except Exception:  # noqa: BLE001 - a broken encoder still serves the PNG bytes
        return png_bytes
