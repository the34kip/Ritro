"""Pure helpers for the advanced /downloads filters (release 110).

The directory keeps its filters simple on the query string: platform, release year range,
minimum rating and size range (in MB). Everything here is pure Python so the API route can
use it and the tests can check it without a database.

Platform uses the same tokens as ``listing_editions.platform`` (pc, android, ios, console,
mac, linux, other). The site speaks of the desktop build as «ویندوز» / ``win``; that token is
accepted as an alias of ``pc``. Today the directory panel offers only Windows, but the field
and the normalizer already understand the rest so adding another option is a front-end line.

Sizes are stored on a listing as a publisher-typed label («۲۶ مگابایت», «۱.۴ GB»), so the
size filter compares the parsed value in bytes. A label with no readable number never
matches an active size filter.
"""
from __future__ import annotations

import re
from datetime import date, datetime

PLATFORM_ALIASES = {
    "win": "pc",
    "windows": "pc",
    "pc": "pc",
    "ویندوز": "pc",
    "کامپیوتر": "pc",
    "android": "android",
    "اندروید": "android",
    "ios": "ios",
    "console": "console",
    "mac": "mac",
    "macos": "mac",
    "linux": "linux",
    "other": "other",
}
PLATFORMS = ("pc", "android", "ios", "console", "mac", "linux", "other")

_DIGITS = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫",
    "01234567890123456789.",
)

MB = 1024 * 1024
GB = 1024 * MB
TB = 1024 * GB

_UNIT_BYTES = {
    "بایت": 1, "بایت‌ها": 1, "bytes": 1, "byte": 1, "b": 1,
    "کیلوبایت": 1024, "کیلو": 1024, "kb": 1024, "kib": 1024, "k": 1024,
    "مگابایت": MB, "مگا": MB, "mb": MB, "mib": MB, "m": MB, "megabyte": MB, "megabytes": MB,
    "گیگابایت": GB, "گیگ": GB, "gb": GB, "gib": GB, "g": GB, "gigabyte": GB, "gigabytes": GB,
    "ترابایت": TB, "ترا": TB, "tb": TB, "tib": TB, "t": TB, "terabyte": TB, "terabytes": TB,
}

_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([A-Za-z\u0600-\u06FF\u200c]*)")


def normalize_platform(value: str | None, *, default: str = "") -> str:
    """A platform token from a query string: ``win``/``pc`` → ``pc``; unknown → default."""
    raw = str(value or "").strip().lower()
    if not raw:
        return default
    token = PLATFORM_ALIASES.get(raw, raw)
    return token if token in PLATFORMS else default


def matches_platform(platforms, wanted: str | None) -> bool:
    """True when a listing's edition platforms satisfy the filter.

    A listing with no edition platforms at all counts as the desktop/Windows build, because
    that is what the directory is for and a listing saved before editions existed still
    belongs under «ویندوز». Any other platform needs to appear in its platforms list.
    """
    wanted_token = normalize_platform(wanted)
    if not wanted_token:
        return True
    known = [str(item or "").strip().lower() for item in (platforms or []) if str(item or "").strip()]
    if wanted_token == "pc":
        return not known or "pc" in known
    return wanted_token in known


def parse_size_bytes(label: str | None) -> int | None:
    """Turn a publisher size label into bytes, or None when it has no readable number.

    Handles Persian and Arabic digits, Persian unit words and Latin abbreviations:
    «۲۶ مگابایت» → 26 MiB, «۱.۴ GB» → 1.4 GiB, «۵۰۰ کیلوبایت» → 500 KiB.
    """
    text = str(label or "").strip().translate(_DIGITS).replace(",", ".")
    if not text:
        return None
    match = _SIZE_RE.search(text)
    if not match:
        return None
    try:
        number = float(match.group(1))
    except ValueError:
        return None
    if number <= 0:
        return None
    unit_raw = match.group(2).strip().lower().replace(" ", "")
    unit = _UNIT_BYTES.get(unit_raw)
    if unit is None:
        # A bare number on a size field is conventionally megabytes.
        unit = MB if not unit_raw else None
    if unit is None:
        return None
    return int(round(number * unit))


def normalize_mb(value) -> float | None:
    """A positive size bound in megabytes, or None for empty/invalid/zero."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0 or number != number:   # also rejects NaN
        return None
    return number


def matches_size(label: str | None, min_mb=None, max_mb=None) -> bool:
    """True when a listing's size label is inside the active range (inclusive).

    With no bounds every listing matches (even one with an empty label). Once a bound is
    set, an unreadable or missing size is left out rather than guessed.
    """
    low = normalize_mb(min_mb)
    high = normalize_mb(max_mb)
    if low is None and high is None:
        return True
    size = parse_size_bytes(label)
    if size is None:
        return False
    if low is not None and size < low * MB:
        return False
    if high is not None and size > high * MB:
        return False
    return True


def normalize_year(value) -> int | None:
    """A plausible release year (1970..2100), else None."""
    try:
        year = int(str(value).strip()) if str(value).strip() else 0
    except (TypeError, ValueError):
        return None
    return year if 1970 <= year <= 2100 else None


def normalize_rating(value) -> float | None:
    """A rating bound between 0 and 5, else None. Zero means «no bound»."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number <= 0:
        return None
    return min(5.0, round(number, 2))


def release_year(value) -> int | None:
    """Year of a datetime/date value, or None."""
    if isinstance(value, datetime):
        return value.year
    if isinstance(value, date):
        return value.year
    return None


def year_in_range(value, year_from=None, year_to=None) -> bool:
    """True when a date falls in the active (inclusive) year range.

    No bounds → always true; a row with no date never matches an active bound.
    """
    start = normalize_year(year_from)
    end = normalize_year(year_to)
    if start is None and end is None:
        return True
    year = release_year(value)
    if year is None:
        return False
    if start is not None and year < start:
        return False
    if end is not None and year > end:
        return False
    return True


def parse_directory_filters(*, platform: str = "win", year_from="", year_to="",
                            min_rating="", size_min="", size_max="") -> dict:
    """Normalize the advanced query params once, for the route and the response."""
    start = normalize_year(year_from)
    end = normalize_year(year_to)
    if start is not None and end is not None and start > end:
        start, end = end, start
    return {
        "platform": normalize_platform(platform, default="pc"),
        "year_from": start,
        "year_to": end,
        "min_rating": normalize_rating(min_rating),
        "size_min": normalize_mb(size_min),
        "size_max": normalize_mb(size_max),
    }


def sort_options() -> tuple[str, ...]:
    """Every sort key the directory accepts."""
    return ("newest", "oldest", "updated", "rating", "popular", "downloads", "title")
