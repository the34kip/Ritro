"""Editions and DLCs of a listing («نسخه‌ها و DLCها»).

One game page may offer several downloads: a PC build, a mobile build, a console build and
its DLCs. Each is a row of ``listing_editions`` with its own platform, size, format, parts
and archive password. The listing's own ``version``/``download_parts``/
``archive_password`` stay the default edition, so a listing that predates this table keeps
rendering exactly as it did.

Two rules the API and the panel share, enforced here so they cannot drift:

* at most ``MAX_EDITIONS`` (10) rows per listing;
* at most one row marked ``is_default`` per (platform, kind) pair — a platform has one
  "first" download, and its DLCs are listed separately.

Everything here is pure Python except ``sync`` and the read helpers.
"""
from __future__ import annotations

from app.models import ListingEdition
from app.services.downloads import (
    DownloadValidationError,
    clean_text,
    normalize_parts,
)

EDITION_KINDS = ("edition", "dlc")
EDITION_KIND_LABELS_FA = {"edition": "نسخه", "dlc": "DLC"}

PLATFORMS = ("pc", "android", "ios", "console", "mac", "linux", "other")
PLATFORM_LABELS_FA = {
    "pc": "کامپیوتر",
    "android": "اندروید",
    "ios": "آی‌او‌اس",
    "console": "کنسول",
    "mac": "مک",
    "linux": "لینوکس",
    "other": "دیگر",
}
# The short token a card pill and a platform logo row use («PC», «اندروید»).
PLATFORM_SHORT_FA = {
    "pc": "PC",
    "android": "اندروید",
    "ios": "iOS",
    "console": "کنسول",
    "mac": "مک",
    "linux": "لینوکس",
    "other": "سایر",
}
PLATFORM_ALIASES = {
    "windows": "pc", "win": "pc", "کامپیوتر": "pc", "ویندوز": "pc", "pc": "pc",
    "اندروید": "android", "اندرویید": "android", "android": "android",
    "ios": "ios", "آی‌او‌اس": "ios", "آی او اس": "ios",
    "playstation": "console", "ps": "console", "xbox": "console", "nintendo": "console",
    "کنسول": "console", "console": "console",
    "mac": "mac", "macos": "mac", "مک": "mac",
    "linux": "linux", "لینوکس": "linux",
    "other": "other", "سایر": "other", "دیگر": "other",
}

MAX_EDITIONS = 6
TITLE_MAX = 120
VERSION_MAX = 40
SIZE_LABEL_MAX = 40
FORMAT_MAX = 16
NOTES_MAX = 4000
PASSWORD_MAX = 40


def normalize_platform(raw) -> str:
    """A short platform token; the Persian and the long spellings are accepted too."""
    text = str(raw or "").strip().lower()
    token = PLATFORM_ALIASES.get(text, text)
    if token not in PLATFORMS:
        raise DownloadValidationError("platform", "پلتفرم باید یکی از pc، android، ios، console، mac، linux یا other باشد.")
    return token


def normalize_edition_kind(raw) -> str:
    text = str(raw or "edition").strip().lower()
    aliases = {"نسخه": "edition", "بازی": "edition", "dlc": "dlc", "dcl": "dlc", "الحاقی": "dlc"}
    token = aliases.get(text, text)
    if token not in EDITION_KINDS:
        raise DownloadValidationError("kind", "نوع نسخه باید edition یا dlc باشد.")
    return token


def clean_edition(raw) -> dict:
    """One edition of the panel's repeater, normalized. Stores no URL check of its own:
    ``normalize_parts`` already runs every link through the one URL validator."""
    if not isinstance(raw, dict):
        raise DownloadValidationError("editions", "هر نسخه باید یک شیء باشد.")
    kind = normalize_edition_kind(raw.get("kind"))
    platform = normalize_platform(raw.get("platform"))
    title = clean_text(raw.get("title"), field="title", max_length=TITLE_MAX)
    if not title:
        # A row with no title still has to say what it is; the label is derived from the
        # platform and the kind, never invented beyond that.
        label = PLATFORM_LABELS_FA[platform]
        title = f"DLC · {label}" if kind == "dlc" else f"نسخهٔ {label}"
    parts = normalize_parts(raw.get("download_parts"), required=False)
    password = clean_text(raw.get("archive_password"), field="archive_password",
                          max_length=PASSWORD_MAX)
    return {
        "kind": kind,
        "platform": platform,
        "title": title,
        "version": clean_text(raw.get("version"), field="version", max_length=VERSION_MAX),
        "size_label": clean_text(raw.get("size_label"), field="size_label", max_length=SIZE_LABEL_MAX),
        "file_format": clean_text(raw.get("file_format"), field="file_format",
                                  max_length=FORMAT_MAX).upper(),
        "notes": clean_text(raw.get("notes"), field="notes", max_length=NOTES_MAX, multiline=True),
        "download_parts": parts,
        "archive_password": password,
        "is_default": bool(raw.get("is_default")),
    }


def normalize_editions(raw) -> list[dict]:
    """The complete list of a listing's editions, in the order the panel shows them."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise DownloadValidationError("editions", "نسخه‌ها باید فهرست باشند.")
    if len(raw) > MAX_EDITIONS:
        raise DownloadValidationError("editions", f"حداکثر {MAX_EDITIONS} نسخه برای هر مطلب مجاز است.")
    rows = []
    for item in raw:
        row = clean_edition(item)
        if isinstance(item, dict) and item.get("id") is not None:
            try:
                row["id"] = int(item["id"])
            except (TypeError, ValueError):
                raise DownloadValidationError("editions", "شناسهٔ نسخه معتبر نیست.") from None
        rows.append(row)
    defaults: set[tuple[str, str]] = set()
    for row in rows:
        if not row["is_default"]:
            continue
        pair = (row["platform"], row["kind"])
        if pair in defaults:
            raise DownloadValidationError(
                "editions",
                "برای هر پلتفرم فقط یک نسخه می‌تواند پیش‌فرض باشد؛ تیک پیش‌فرض را از یکی بردار.")
        defaults.add(pair)
    return rows


def ordered(query):
    return query.order_by(ListingEdition.sort_order.asc(), ListingEdition.id.asc())


def list_for(db, listing_id: int) -> list[ListingEdition]:
    return ordered(db.query(ListingEdition).filter(ListingEdition.listing_id == int(listing_id))).all()


def labels(row) -> dict:
    return {"kind_label": EDITION_KIND_LABELS_FA.get(row.kind, row.kind),
            "platform_label": PLATFORM_LABELS_FA.get(row.platform, row.platform),
            "platform_short": PLATFORM_SHORT_FA.get(row.platform, row.platform)}


def payload(row: ListingEdition) -> dict:
    out = {
        "id": row.id,
        "listing_id": row.listing_id,
        "kind": row.kind,
        "platform": row.platform,
        "title": row.title or "",
        "version": row.version or "",
        "size_label": row.size_label or "",
        "file_format": row.file_format or "",
        "notes": row.notes or "",
        "download_parts": list(row.download_parts or []),
        "parts_count": len(row.download_parts or []),
        "archive_password": row.archive_password or "",
        "is_default": bool(row.is_default),
        "sort_order": int(row.sort_order or 0),
    }
    out.update(labels(row))
    return out


def summary(rows: list[ListingEdition]) -> dict:
    """What a card needs without its parts: which platforms, how many editions and DLCs.

    ``first_part_url`` and ``parts_count`` let a listing whose links live only inside its
    editions still show a download link and a part count on cards and SEO data.
    """
    platforms: list[str] = []
    first_part_url = ""
    parts_count = 0
    for row in rows:
        if row.kind == "edition" and row.platform not in platforms:
            platforms.append(row.platform)
        parts = row.download_parts if isinstance(row.download_parts, list) else []
        parts_count += len(parts)
        if not first_part_url:
            for part in parts:
                if isinstance(part, dict) and str(part.get("url") or "").strip():
                    first_part_url = str(part["url"]).strip()
                    break
    return {
        "platforms": platforms,
        "editions_count": len(rows),
        "dlc_count": sum(1 for row in rows if row.kind == "dlc"),
        "has_editions": bool(rows),
        "first_part_url": first_part_url,
        "parts_count": parts_count,
    }


def summary_map(db, listing_ids) -> dict[int, dict]:
    """Summary for many listings in one query, for the cards of a page."""
    ids = [int(value) for value in listing_ids]
    if not ids:
        return {}
    grouped: dict[int, list[ListingEdition]] = {}
    for row in (db.query(ListingEdition)
                  .filter(ListingEdition.listing_id.in_(ids))
                  .order_by(ListingEdition.listing_id.asc(), ListingEdition.sort_order.asc(),
                            ListingEdition.id.asc()).all()):
        grouped.setdefault(row.listing_id, []).append(row)
    return {listing_id: summary(rows) for listing_id, rows in grouped.items()}


def summary_for(db, listing_id: int) -> dict:
    return summary(list_for(db, listing_id))


def for_platform(rows: list, platform: str) -> dict | None:
    """The edition a platform logo opens: its default build, else the first one it has."""
    wanted = [row for row in rows if str(getattr(row, "platform", "")) == platform]
    if not wanted:
        return None
    for row in wanted:
        if getattr(row, "is_default", False) and getattr(row, "kind", "") == "edition":
            return row
    for row in wanted:
        if getattr(row, "kind", "") == "edition":
            return row
    return wanted[0]


def sync(db, listing, rows: list[dict]) -> list[ListingEdition]:
    """Replace a listing's editions with exactly these rows, keeping ids where sent.

    The panel sends the full list on every save, so a row that is no longer in it is
    deleted and a row without an id is created. ``sort_order`` is the position in the
    list. Nothing here commits: the caller commits with the rest of the listing.
    """
    existing = {row.id: row for row in list_for(db, listing.id)}
    kept: set[int] = set()
    result: list[ListingEdition] = []
    for index, clean in enumerate(rows):
        row_id = clean.pop("id", None)
        target = existing.get(int(row_id)) if row_id is not None else None
        if row_id is not None and target is None:
            raise DownloadValidationError("editions", "این نسخه روی همین مطلب پیدا نشد.")
        if target is None:
            target = ListingEdition(listing_id=listing.id)
            db.add(target)
        else:
            kept.add(target.id)
        for key, value in clean.items():
            setattr(target, key, value)
        target.sort_order = index
        result.append(target)
    for row_id, row in existing.items():
        if row_id not in kept:
            db.delete(row)
    db.flush()
    return result
