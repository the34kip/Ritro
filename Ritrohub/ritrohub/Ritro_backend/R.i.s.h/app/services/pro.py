"""Pro accounts and the per-listing special appearance (release 78).

A Pro account is granted only by the owner (``users.is_pro`` plus an optional
``users.pro_expires_at``).  ``is_pro`` here is the single answer every route and payload
asks: the flag must be on and an expiry, when set, must still be in the future.

The appearance of one listing lives in ``download_listings.pro_appearance`` as a small
JSON object::

    {"hide_logo": true, "accent": "#ABAB7C", "background": "#0b0b0b",
     "background_image": "/data/uploads/listings/....webp"}

Only the keys that differ from the defaults are kept; an empty result is stored as NULL
so a listing without any special look renders exactly as before.  Every value is checked
against the small palettes below; anything else is refused, never stored.  This module is
pure Python so it can be tested without a database.
"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta, timezone

# Accent colours the listing page may use (default is #ABAB7C). The olive family stays
# first and is the only one the Pro star uses.
ACCENTS = {
    "#ABAB7C": "زیتونی",
    "#C9A227": "طلایی",
    "#8FA3AD": "فولادی",
    "#A85D5D": "آجری",
    "#8E7CC3": "بنفش",
}
# Background colours (default stays #000000). All are very dark so text stays readable.
BACKGROUNDS = {
    "#000000": "مشکی",
    "#0b0b0b": "ذغالی",
    "#121212": "گرافیتی",
    "#151515": "خاکستری تیره",
    "#0b1014": "سرمه‌ای تیره",
}
# Release 101: staff accounts are Pro automatically (no DB row, no expiry).
STAFF_PRO_ROLES = frozenset({"content_admin", "admin", "owner"})
ADMIN_PRO_CAPABILITIES = ("manage_users", "manage_ads", "manage_staff", "publish_listings")

PRO_STAR_COLOR = "#ABAB7C"
PRO_MARKER_FA = "پرو"
PRO_DENIED_FA = "ظاهر خاص فقط برای حساب‌های پرو بازه؛ از مالک بخواد حساب‌ات رو پرو کنه."

_ACCENT_LOOKUP = {key.lower(): key for key in ACCENTS}
_BG_LOOKUP = {key.lower(): key for key in BACKGROUNDS}
_SAFE_IMAGE_PATH = re.compile(r"^/(?:assets|data)/[A-Za-z0-9._/\-]+$")
_URL_IMAGE = re.compile(r"^https?://[^\s\"'<>\\]+$", re.IGNORECASE)
# Asia/Tehran is UTC+03:30 all year since Iran dropped daylight saving in 2022.
TEHRAN_OFFSET = timedelta(hours=3, minutes=30)


def is_pro(user, now: datetime | None = None, db=None) -> bool:
    """True for staff (automatic, unlimited Pro) and for an active Pro account.

    Release 101: any staff account (role content_admin, admin or owner, or an account
    holding an admin capability) is Pro without a DB row and with no expiry. Everybody
    else needs ``users.is_pro`` on and the optional expiry still in the future.
    """
    if is_staff_pro(user, db=db):
        return True
    if user is None or not bool(getattr(user, "is_pro", False)):
        return False
    expires = getattr(user, "pro_expires_at", None)
    if expires is None:
        return True
    if isinstance(expires, str):
        try:
            expires = datetime.fromisoformat(expires.replace("Z", "+00:00"))
        except ValueError:
            return False
    if not isinstance(expires, datetime):
        return True
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return expires > current


def is_staff_pro(user, db=None) -> bool:
    """Staff accounts get Pro automatically, unlimited, without a users.is_pro row."""
    if user is None:
        return False
    role = str(getattr(user, "role", "") or "").strip().lower()
    if role in STAFF_PRO_ROLES:
        return True
    if db is not None:
        try:
            from app.services.roles import has_capability
            return any(has_capability(user, cap, db) for cap in ADMIN_PRO_CAPABILITIES)
        except Exception:
            return False
    return False


def pro_payload(user) -> dict:
    """The two public-safe fields about an account's Pro state."""
    active = is_pro(user)
    expires = getattr(user, "pro_expires_at", None)
    return {
        "is_pro": active,
        "pro_expires_at": expires.isoformat() if hasattr(expires, "isoformat") else None,
    }


def clean_pro_expiry(raw) -> datetime | None:
    """Parse the owner's optional expiry: ISO date or datetime; empty means no expiry.

    A date alone means the end of that day in Tehran time (23:59:59 +03:30), so choosing
    today keeps Pro through today rather than ending it at midnight UTC.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if len(text) == 10 and re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        try:
            day = datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("تاریخ پایان معتبر نیست؛ مثل 2027-01-20 بنویس.") from None
        tehran = timezone(TEHRAN_OFFSET)
        return datetime.combine(day, time(23, 59, 59), tzinfo=tehran).astimezone(timezone.utc)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("تاریخ پایان معتبر نیست؛ مثل 2027-01-20 یا 2027-01-20T12:00:00Z بنویس.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean_image_ref(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) > 1024 or ".." in text or any(ch.isspace() for ch in text):
        raise ValueError("آدرس تصویر زمینه معتبر نیست.")
    if _SAFE_IMAGE_PATH.match(text):
        return text
    if _URL_IMAGE.match(text):
        return text
    raise ValueError("آدرس تصویر زمینه باید آدرس یک تصویر روی خود سایت یا یک لینک https باشد.")


def normalize_appearance(data) -> dict | None:
    """Clean one pro_appearance object; returns None when nothing special is set.

    Accepts a plain dict (or pydantic model_dump result). Raises ``ValueError`` with a
    Persian message for a value outside the palette or an unsafe image address.
    """
    if data is None:
        return None
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    if not isinstance(data, dict):
        raise ValueError("ظاهر خاص باید یک شیء باشد.")
    hide = bool(data.get("hide_logo"))
    accent_raw = str(data.get("accent") or "").strip()
    accent = ""
    if accent_raw:
        key = accent_raw if accent_raw.startswith("#") else "#" + accent_raw
        accent = _ACCENT_LOOKUP.get(key.lower(), "")
        if not accent:
            raise ValueError("رنگ اکسنت از فهرست رنگ‌های مجاز نیست.")
    background_raw = str(data.get("background") or "").strip()
    background = ""
    if background_raw:
        key = background_raw if background_raw.startswith("#") else "#" + background_raw
        background = _BG_LOOKUP.get(key.lower(), "")
        if not background:
            raise ValueError("رنگ زمینه از فهرست رنگ‌های مجاز نیست.")
    image = _clean_image_ref(data.get("background_image"))
    out: dict = {}
    if hide:
        out["hide_logo"] = True
    if accent:
        out["accent"] = accent
    if background:
        out["background"] = background
    if image:
        out["background_image"] = image
    return out or None


def public_appearance(value) -> dict:
    """The stored appearance as the public API may hand it out (never raises)."""
    if not isinstance(value, dict):
        return {}
    try:
        return normalize_appearance(value) or {}
    except ValueError:
        # A manually edited row with an unknown colour: expose only what is safe.
        out: dict = {}
        if bool(value.get("hide_logo")):
            out["hide_logo"] = True
        return out


__all__ = [
    "ACCENTS", "BACKGROUNDS", "PRO_DENIED_FA", "PRO_MARKER_FA", "PRO_STAR_COLOR",
    "ADMIN_PRO_CAPABILITIES", "STAFF_PRO_ROLES", "clean_pro_expiry", "is_pro", "is_staff_pro",
    "normalize_appearance", "pro_payload",
    "public_appearance",
]
