"""Pure validation helpers for user collections (release 110).

A collection is a public, ordered list of approved listings made by a signed-in account.
The API accepts a name, an optional slug, a short description and up to 50 listing ids.
Nothing here touches the database: the route resolves slug collisions and approval state.
"""
from __future__ import annotations

import re
import secrets

from app.services.downloads import slugify

MAX_COLLECTION_ITEMS = 50
NAME_MIN, NAME_MAX = 3, 80
DESCRIPTION_MAX = 300
SLUG_MAX = 60
_SLUG_OK = re.compile(r"^[a-z0-9\u0600-\u06FF-]+$")


class CollectionError(ValueError):
    """A refused collection field, with the Persian message and the field name."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def clean_name(raw) -> str:
    name = " ".join(str(raw or "").split()).strip()
    if not name:
        raise CollectionError("name", "اسم مجموعه رو بنویس.")
    if len(name) < NAME_MIN:
        raise CollectionError("name", "اسم مجموعه باید حداقل ۳ حرف باشه.")
    if len(name) > NAME_MAX:
        raise CollectionError("name", "اسم مجموعه حداکثر ۸۰ حرف می‌تونه باشه.")
    return name


def clean_description(raw) -> str:
    text = " ".join(str(raw or "").split()).strip()
    if len(text) > DESCRIPTION_MAX:
        raise CollectionError("description", "توضیح مجموعه حداکثر ۳۰۰ حرف می‌تونه باشه.")
    return text


def clean_slug(raw, name: str = "") -> str:
    """An explicit slug if given (lowercase letters/digits/Persian/dashes), else from name."""
    given = str(raw or "").strip().lower()
    if given:
        if given.startswith("http://") or given.startswith("https://"):
            raise CollectionError("slug", "آدرس یکتا فقط اسم کوتاه لاتین است، نه لینک کامل.")
        if len(given) < 2 or len(given) > SLUG_MAX:
            raise CollectionError("slug", "آدرس یکتا باید بین ۲ تا ۶۰ حرف باشه.")
        if not _SLUG_OK.match(given):
            raise CollectionError("slug", "آدرس یکتا فقط حروف، عدد و خط تیره می‌گیره.")
        return given
    base = slugify(name, fallback="collection")[:SLUG_MAX].strip("-") or "collection"
    return base


def unique_collection_slug(db, model, slug: str) -> str:
    """``slug`` when free, else ``slug-xxxxxx`` so two collections never collide."""
    candidate = slug
    for _ in range(6):
        exists = db.query(model.id).filter(model.slug == candidate).first()
        if not exists:
            return candidate
        candidate = f"{slug[:SLUG_MAX - 7]}-{secrets.token_hex(3)}"
    return f"{slug[:SLUG_MAX - 12]}-{secrets.token_hex(6)}"


def clean_listing_ids(raw) -> list[int]:
    """Deduplicated positive listing ids in the given order, max 50."""
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise CollectionError("listing_ids", "فهرست آیتم‌ها باید شماره‌ای باشد.")
    out: list[int] = []
    seen: set[int] = set()
    for value in raw:
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise CollectionError("listing_ids", "شمارهٔ آیتم‌ها درست نیست.") from None
        if number <= 0:
            raise CollectionError("listing_ids", "شمارهٔ آیتم‌ها درست نیست.")
        if number in seen:
            continue
        seen.add(number)
        out.append(number)
        if len(out) > MAX_COLLECTION_ITEMS:
            raise CollectionError("listing_ids", "هر مجموعه حداکثر ۵۰ آیتم می‌تونه داشته باشه.")
    return out


def normalize_collection_payload(data: dict) -> dict:
    """Validate one create/update body and return the clean fields."""
    data = data or {}
    name = clean_name(data.get("name"))
    return {
        "name": name,
        "slug": clean_slug(data.get("slug"), name),
        "description": clean_description(data.get("description")),
        "listing_ids": clean_listing_ids(data.get("listing_ids")),
    }


def collection_url(slug: str) -> str:
    """The public page path of a collection."""
    from urllib.parse import quote

    return f"/collections/{quote(str(slug or '').strip(), safe='')}"
