"""Profile and upload-group appearance (release 81).

Mirrors the Pro listing appearance (``app.services.pro``): a small JSON object per
account / per upload group, only the keys that differ from the defaults, every colour
checked against the same small palettes and every image address checked to be either a
local ``/assets`` or ``/data`` path or a plain https address. Nothing is stored unchecked.

User profile appearance (``users.profile_appearance``)::

    {"avatar": "/data/uploads/profiles/....webp",
     "banner": "/data/uploads/profiles/....webp",
     "background": "#0b0b0b", "accent": "#8FA3AD",
     "bio": "يه توضيح کوتاه", "pinned": [12, 40]}

* Every account may set the basics: avatar, short bio and pinned favourite games.
* The fancy parts — banner image, background colour and accent colour — are Pro only;
  a non-Pro request that carries one of them is refused (``PermissionError``).

Upload group appearance (``upload_groups.profile_appearance``)::

    {"logo": "/data/uploads/groups/....webp",
     "banner": "/data/uploads/groups/....webp",
     "background": "#0b0b0b", "accent": "#C9A227"}

The group owner (leader) may set all four plus the description on the group page.

Pure Python (stdlib + ``app.services.pro``) so it can be tested without a database.
"""
from __future__ import annotations

import re

from app.services import pro

# The same palette the Pro listing appearance uses, so the site keeps one colour list.
ACCENTS = dict(pro.ACCENTS)
BACKGROUNDS = dict(pro.BACKGROUNDS)
ACCENT_LOOKUP = {key.lower(): key for key in ACCENTS}
BG_LOOKUP = {key.lower(): key for key in BACKGROUNDS}

PRO_ONLY_MESSAGE_FA = "بنر و رنگ‌های پروفایل فقط برای حساب پرو بازه؛ از مالک بخواه حساب‌ات را پرو کند."
PRO_ONLY_FIELDS = ("banner", "background", "accent")

BIO_MAX = 240
PINNED_MAX = 4
PINNED_KINDS = ("game", "featured")
DESCRIPTION_MAX = 500
USER_IMAGE_DIR = "profiles"
GROUP_IMAGE_DIR = "groups"

_SAFE_IMAGE_PATH = re.compile(r"^/(?:assets|data)/[A-Za-z0-9._/\-]+$")
_URL_IMAGE = re.compile(r"^https?://[^\s\"'<>\\]+$", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]{0,200}>")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_image_ref(value, field: str = "تصویر") -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) > 1024 or ".." in text or any(ch.isspace() for ch in text):
        raise ValueError(f"آدرس {field} معتبر نیست.")
    if _SAFE_IMAGE_PATH.match(text):
        return text
    if _URL_IMAGE.match(text):
        return text
    raise ValueError(f"آدرس {field} باید آدرس تصویر روی خود سایت یا یک لینک https باشد.")


def _clean_color(value, lookup: dict, field: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    key = raw if raw.startswith("#") else "#" + raw
    found = lookup.get(key.lower(), "")
    if not found:
        raise ValueError(f"رنگ {field} از فهرست رنگ‌های مجاز نیست.")
    return found


def clean_bio(value) -> str:
    """A short plain-text bio: no HTML, no control characters, one clean line."""
    text = _CONTROL_RE.sub(" ", str(value or ""))
    text = " ".join(text.split())
    if _TAG_RE.search(text):
        raise ValueError("متن بیو نباید تگ HTML داشته باشد.")
    if len(text) > BIO_MAX:
        raise ValueError(f"بیو حداکثر {BIO_MAX} حرف است.")
    return text


def normalize_pinned(value) -> list[int]:
    """Up to PINNED_MAX unique listing ids, in the order the user picked them."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError("فهرست بازی‌های پین‌شده باید یک فهرست باشد.")
    out: list[int] = []
    for raw in value:
        if isinstance(raw, bool):
            continue
        try:
            number = int(raw)
        except (TypeError, ValueError):
            continue
        if number <= 0 or number > 2_147_483_647:
            continue
        if number not in out:
            out.append(number)
        if len(out) >= PINNED_MAX:
            break
    return out


def normalize_user_appearance(data, *, is_pro: bool) -> dict | None:
    """Clean one user profile appearance; None when nothing is set.

    Raises ``PermissionError`` (message ``PRO_ONLY_MESSAGE_FA``) when a non-Pro account
    sends a fancy field, and ``ValueError`` with a Persian message for an invalid value.
    """
    if data is None:
        return None
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    if not isinstance(data, dict):
        raise ValueError("ظاهر پروفایل باید یک شیء باشد.")
    banner = _clean_image_ref(data.get("banner"), "بنر")
    background = _clean_color(data.get("background"), BG_LOOKUP, "زمینه")
    accent = _clean_color(data.get("accent"), ACCENT_LOOKUP, "اکسنت")
    if not is_pro and (banner or background or accent):
        raise PermissionError(PRO_ONLY_MESSAGE_FA)
    avatar = _clean_image_ref(data.get("avatar"), "آواتار")
    bio = clean_bio(data.get("bio"))
    pinned = normalize_pinned(data.get("pinned"))
    out: dict = {}
    if avatar:
        out["avatar"] = avatar
    if banner:
        out["banner"] = banner
    if background:
        out["background"] = background
    if accent:
        out["accent"] = accent
    if bio:
        out["bio"] = bio
    if pinned:
        out["pinned"] = pinned
    return out or None


def public_user_appearance(value) -> dict:
    """The stored user appearance as the public API may hand it out (never raises)."""
    if not isinstance(value, dict):
        return {}
    out: dict = {}
    for key in ("avatar", "banner", "background", "accent", "bio"):
        raw = value.get(key)
        try:
            if key in {"avatar", "banner"}:
                clean = _clean_image_ref(raw, key)
            elif key == "background":
                clean = _clean_color(raw, BG_LOOKUP, "زمینه")
            elif key == "accent":
                clean = _clean_color(raw, ACCENT_LOOKUP, "اکسنت")
            else:
                clean = clean_bio(raw)
        except ValueError:
            clean = ""
        if clean:
            out[key] = clean
    try:
        pinned = normalize_pinned(value.get("pinned"))
    except ValueError:
        pinned = []
    if pinned:
        out["pinned"] = pinned
    return out


def normalize_group_appearance(data) -> dict | None:
    """Clean one upload group's appearance; None when nothing is set."""
    if data is None:
        return None
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    if not isinstance(data, dict):
        raise ValueError("ظاهر گروه باید یک شیء باشد.")
    logo = _clean_image_ref(data.get("logo"), "لوگو")
    banner = _clean_image_ref(data.get("banner"), "بنر")
    background = _clean_color(data.get("background"), BG_LOOKUP, "زمینه")
    accent = _clean_color(data.get("accent"), ACCENT_LOOKUP, "اکسنت")
    out: dict = {}
    if logo:
        out["logo"] = logo
    if banner:
        out["banner"] = banner
    if background:
        out["background"] = background
    if accent:
        out["accent"] = accent
    return out or None


def public_group_appearance(value) -> dict:
    if not isinstance(value, dict):
        return {}
    out: dict = {}
    for key in ("logo", "banner"):
        try:
            clean = _clean_image_ref(value.get(key), key)
        except ValueError:
            clean = ""
        if clean:
            out[key] = clean
    for key, lookup, label in (("background", BG_LOOKUP, "زمینه"),
                               ("accent", ACCENT_LOOKUP, "اکسنت")):
        try:
            clean = _clean_color(value.get(key), lookup, label)
        except ValueError:
            clean = ""
        if clean:
            out[key] = clean
    return out


def clean_group_description(value) -> str:
    text = _CONTROL_RE.sub(" ", str(value or ""))
    text = " ".join(text.split())
    if _TAG_RE.search(text):
        raise ValueError("توضیح گروه نباید تگ HTML داشته باشد.")
    return text[:DESCRIPTION_MAX].strip()


def palette_options() -> dict:
    """The colour lists and limits the panel shows next to the pickers."""
    return {
        "accents": [{"value": key, "label": label} for key, label in ACCENTS.items()],
        "backgrounds": [{"value": key, "label": label} for key, label in BACKGROUNDS.items()],
        "bio_max": BIO_MAX,
        "pinned_max": PINNED_MAX,
        "pro_message": PRO_ONLY_MESSAGE_FA,
    }


__all__ = [
    "ACCENTS", "BACKGROUNDS", "BIO_MAX", "DESCRIPTION_MAX", "GROUP_IMAGE_DIR",
    "PINNED_KINDS", "PINNED_MAX", "PRO_ONLY_FIELDS", "PRO_ONLY_MESSAGE_FA",
    "USER_IMAGE_DIR", "clean_bio", "clean_group_description", "normalize_group_appearance",
    "normalize_pinned", "normalize_user_appearance", "palette_options",
    "public_group_appearance", "public_user_appearance",
]
