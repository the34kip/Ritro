"""The tag registry behind the tag pages, the homepage chips and the publishing form.

One ``tags`` row per tag is the authority for its display name, its URL slug, its aliases
and how many approved listings carry it. Nothing here decides who may publish a listing;
it only keeps the registry in step with the listings that are saved.

Rules that hold everywhere in this module:

* ``tag_slug`` is the single function that turns a tag into a URL part, so a lookup and a
  link always agree — including tags like ``Deadlock#`` (the ``#`` is dropped) and
  Persian names with a ZWNJ (it becomes a hyphen).
* A tag a regular contributor invents is stored on the listing as *pending*
  (``DownloadListing.tags_pending``) and its registry row stays ``approved = False``, so
  it never shows on the tag index or counts publicly until staff approve it.
* ``usage_count`` is the number of approved listings carrying the tag. It is recounted
  from the listings whenever they change, never incremented by hand, so it cannot drift.
"""
from __future__ import annotations

import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import func, inspect, text
from sqlalchemy.orm import Session

from app.models import DownloadListing, Tag
from app.services.downloads import tag_key

SCAN_LIMIT = 5000          # listings read in one recount; the site is small by design
PUBLIC_STATUS = "approved"
MAX_ALIASES = 20
# A tag row younger than this is never removed by the automatic sweep: a tag typed into an
# edit form whose listing is not saved yet must survive. 0 means an immediate purge.
DEFAULT_TAG_GRACE_HOURS = 0.0


def tag_slug(name: str) -> str:
    """The URL part of a tag: lowercase, no trailing #, Persian letters kept, rest -> '-'."""
    text = unicodedata.normalize("NFKC", str(name or "")).strip().rstrip("#").strip()
    text = text.replace("\u200c", "-")          # ZWNJ: فارسی‌ساز -> فارسی-ساز
    text = text.lower()
    out: list[str] = []
    for ch in text:
        if ch.isalnum() or ch in {"-", "_", "+"}:
            out.append(ch)
        elif "\u0600" <= ch <= "\u06ff":
            out.append(ch)
        else:
            out.append("-")
    slug = "".join(out)
    while "--" in slug:
        slug = slug.replace("--", "-")
    slug = slug.strip("-_")
    return slug[:80] or "tag"


def clean_tag_name(name: str) -> str:
    text = unicodedata.normalize("NFC", str(name or ""))
    text = " ".join(text.split())
    return text[:60]


# Bilingual genre pairs and common duplicates: one canonical key per tag, Persian label preferred.
GENRE_PAIRS = {
    "action": "اکشن", "adventure": "ماجراجویی", "rpg": "نقش آفرینی",
    "role playing": "نقش آفرینی", "role-playing": "نقش آفرینی", "roleplaying": "نقش آفرینی",
    "indie": "ایندی", "metroidvania": "مترویدوانیا", "shooter": "شوتر",
    "strategy": "استراتژی", "simulation": "شبیه سازی", "sim": "شبیه سازی",
    "horror": "ترسناک", "puzzle": "پازل", "platformer": "پلتفرمر",
    "open world": "جهان باز", "open-world": "جهان باز", "survival": "بقا",
    "racing": "مسابقه ای", "sports": "ورزشی", "fighting": "مبارزه ای",
    "casual": "سرگرمی", "sandbox": "سندباکس", "roguelike": "روگ لایک",
    "roguelite": "روگ لایک", "visual novel": "ویژوال ناول", "stealth": "مخفی کاری",
    "mmo": "ام ام او", "multiplayer": "چند نفره", "singleplayer": "تک نفره",
    "single player": "تک نفره", "story rich": "داستان محور", "anime": "انیمه",
    "pixel graphics": "پیکسل آرت", "music": "موسیقی", "sci-fi": "علمی تخیلی",
    "science fiction": "علمی تخیلی", "fantasy": "فانتزی", "mystery": "معمایی",
    "comedy": "کمدی", "arcade": "آرکید", "crafting": "ساخت و ساز",
    "exploration": "اکتشاف", "pvp": "جی پی پی", "zombie": "زامبی",
    "cyberpunk": "سایبرپانک", "western": "وسترن", "military": "نظامی",
    "physics": "فیزیک", "detective": "کارآگاهی", "card game": "بازی کارتی",
    "gore": "خونین", "violence": "خشن", "mature": "بزرگسال",
    "early access": "دسترسی زودهنگام", "free to play": "رایگان", "story": "داستانی",
    "dungeon crawler": "دانجن کرالر", "souls-like": "سولزلایک", "soulslike": "سولزلایک",
    "hack and slash": "هک اند اسلش", "beat em up": "بیت ام آپ",
    "tower defense": "تاور دیفنس", "turn based": "نوبتی", "real time": "زمان واقعی",
    "atmospheric": "جوی", "funny": "طنز", "cute": "بامزه",
    "relaxing": "آرامش بخش", "dark": "تاریک", "colorful": "رنگی",
    "difficult": "سخت", "fast-paced": "سریع", "female protagonist": "قهرمان زن",
    "multiple endings": "پایان چندگانه", "choices matter": "انتخاب موثر",
}


def _tag_fold(name: str) -> str:
    text = unicodedata.normalize("NFKC", str(name or "")).lower()
    text = text.replace("\u200c", " ").replace("-", " ").replace("_", " ")
    text = text.replace("ي", "ی").replace("ك", "ک")
    return " ".join(text.split())


# canonical key -> Persian label (both directions, plus the Persian label's own key)
_CANON: dict[str, str] = {}
for _en, _fa in GENRE_PAIRS.items():
    _k = _tag_fold(_en)
    _fk = _tag_fold(_fa)
    _CANON[_k] = _fa
    _CANON[_fk] = _fa


def canonical_tag_key(name: str) -> str:
    folded = _tag_fold(name)
    if not folded:
        return ""
    if folded in _CANON:
        return "genre:" + _tag_fold(_CANON[folded])
    return "tag:" + folded


def preferred_tag_label(name: str) -> str:
    folded = _tag_fold(name)
    if folded in _CANON:
        return _CANON[folded]
    return clean_tag_name(name)


def dedupe_tags(names: Iterable[str]) -> list[str]:
    """Drop bilingual duplicates (Indie / ایندی), keeping one label (Persian preferred)."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in names or []:
        name = clean_tag_name(raw)
        if not name:
            continue
        key = canonical_tag_key(name)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(preferred_tag_label(name))
    return out


def find_tag(db: Session, name_or_slug: str) -> Tag | None:
    """Resolve a tag by its slug, its name or one of its aliases."""
    raw = str(name_or_slug or "").strip()
    if not raw:
        return None
    slug = tag_slug(raw)
    row = db.query(Tag).filter(Tag.slug == slug).first()
    if row is not None:
        return row
    key = tag_key(raw)
    for candidate in db.query(Tag).limit(2000).all():
        if tag_key(candidate.name) == key:
            return candidate
        for alias in (candidate.aliases or []):
            if tag_key(alias) == key or tag_slug(alias) == slug:
                return candidate
    return None


def register_tags(db: Session, names: Iterable[str], *, created_by: int | None,
                  auto_approve: bool) -> tuple[list[str], list[str]]:
    """Map tag names to the registry and split them into (public tags, pending tags).

    An existing tag keeps its registry spelling and state. A brand-new tag is created
    approved when ``auto_approve`` (staff or a trusted کاربر ویژه), otherwise it is put
    on the listing as pending and its registry row waits for staff approval.
    """
    public: list[str] = []
    pending: list[str] = []
    seen: set[str] = set()
    seen_rows: set[str] = set()
    for raw in names or []:
        name = clean_tag_name(raw)
        if not name:
            continue
        key = tag_key(name)
        if not key or key in seen:
            continue
        seen.add(key)
        row = find_tag(db, name)
        if row is None:
            row = Tag(name=name, slug=tag_slug(name), aliases=[], usage_count=0,
                      approved=bool(auto_approve), created_by=created_by)
            db.add(row)
            db.flush()
        # An existing row: reuse its spelling. Approve it now when the actor may, so a
        # staff edit can also clear another contributor's pending tag on this listing.
        elif not row.approved and auto_approve:
            row.approved = True
        # Release 74: two spellings can resolve to the same registry row (an alias, or
        # «فارسی‌ساز» and «فارسی ساز» which share a slug). Add the row's name once, so a
        # listing never stores the same tag twice and the editor's chip list stays unique.
        row_key = str(row.slug or tag_slug(row.name))
        if row_key in seen_rows:
            continue
        seen_rows.add(row_key)
        if row.approved:
            public.append(row.name)
        else:
            pending.append(row.name)
    return public, pending


def recounted_counts(db: Session) -> dict[str, int]:
    """slug -> number of approved listings carrying that tag."""
    counts: dict[str, int] = {}
    rows = (db.query(DownloadListing.tags)
              .filter(DownloadListing.status == PUBLIC_STATUS).limit(SCAN_LIMIT).all())
    for (tags,) in rows:
        for name in tags or []:
            key = tag_key(name)
            if key:
                counts[key] = counts.get(key, 0) + 1
    return counts


def recount_tags(db: Session, names: Iterable[str] | None = None, *,
                 purge_grace_hours: float = DEFAULT_TAG_GRACE_HOURS) -> None:
    """Recompute ``usage_count`` from the approved listings (all tags, or just these),
    then drop registry rows that no listing uses any more (within the grace window)."""
    counts = recounted_counts(db)
    query = db.query(Tag)
    wanted = [tag_slug(name) for name in (names or []) if str(name or "").strip()]
    if names is not None and wanted:
        query = query.filter(Tag.slug.in_(wanted))
    elif names is not None:
        purge_unused_tags(db, grace_hours=purge_grace_hours)
        return
    for row in query.all():
        row.usage_count = int(counts.get(row.slug, 0))
    purge_unused_tags(db, grace_hours=purge_grace_hours)


def unused_tag_keys(db: Session) -> set[str]:
    """Keys (``tag_key``) of every tag still named by any listing, approved or not."""
    used: set[str] = set()
    rows = (db.query(DownloadListing.tags, DownloadListing.tags_pending).all())
    for tags, pending in rows:
        for name in list(tags or []) + list(pending or []):
            key = tag_key(name)
            if key:
                used.add(key)
    return used


def _join_table_usage(db: Session) -> tuple[set[str], set[int]] | None:
    """Tag names/keys and ids still linked by a ``listing_tags`` join table.

    The current schema stores tags on the listing as JSON and has no such table, so this
    returns two empty sets there. If a database has the table (an older build or another
    deployment), its rows are read too so a purge never deletes a tag still linked. None
    means the table exists but could not be read, and the purge should not delete anything.
    """
    try:
        inspector = inspect(db.get_bind())
        tables = set(inspector.get_table_names())
    except Exception:
        return set(), set()
    if "listing_tags" not in tables:
        return set(), set()
    try:
        columns = {col["name"] for col in inspector.get_columns("listing_tags")}
        listing_columns = ({col["name"] for col in inspector.get_columns("download_listings")}
                           if "download_listings" in tables else set())
    except Exception:
        return None
    live = ""
    if "listing_id" in columns and "id" in listing_columns:
        live = " WHERE listing_id IN (SELECT id FROM download_listings)"
    ids: set[int] = set()
    keys: set[str] = set()
    try:
        if "tag_id" in columns:
            for (value,) in db.execute(text(f"SELECT DISTINCT tag_id FROM listing_tags{live}")).all():
                if value is not None:
                    ids.add(int(value))
        for column in ("tag_name", "name", "tag", "slug"):
            if column in columns:
                for (value,) in db.execute(text(f"SELECT DISTINCT {column} FROM listing_tags{live}")).all():
                    key = tag_key(value)
                    if key:
                        keys.add(key)
    except Exception:
        return None
    return keys, ids


def _is_fresh(created_at: datetime | None, cutoff: datetime) -> bool:
    """True when the row was created after ``cutoff`` (naive timestamps are UTC)."""
    if created_at is None:
        return False
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at >= cutoff


def purge_unused_tags(db: Session, grace_hours: float = 0.0, *,
                      now: datetime | None = None) -> int:
    """Delete registry rows that no listing carries (neither public tags nor pending).

    ``grace_hours`` keeps rows created within that window: the automatic calls pass 24 so
    a tag made in an edit form that is not saved yet cannot be deleted under it. The
    default 0 removes at once (the script and the staff purge button). Deletion checks
    both the JSON columns on ``download_listings`` and a ``listing_tags`` join table when
    the database has one.
    """
    db.flush()
    join_usage = _join_table_usage(db)
    if join_usage is None:
        return 0
    join_keys, join_ids = join_usage
    used = unused_tag_keys(db) | join_keys
    cutoff = None
    if grace_hours and float(grace_hours) > 0:
        base = now or datetime.now(timezone.utc)
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
        cutoff = base - timedelta(hours=float(grace_hours))
    removed = 0
    for row in db.query(Tag).all():
        if row.id in join_ids:
            continue
        keys = {tag_key(row.name), *{tag_key(alias) for alias in (row.aliases or [])}}
        keys.discard("")
        if keys & used:
            continue
        if cutoff is not None and _is_fresh(row.created_at, cutoff):
            continue
        db.delete(row)
        removed += 1
    # Bilingual/duplicate registry rows: keep one per canonical tag (Persian label preferred).
    groups: dict[str, list[Tag]] = {}
    for row in db.query(Tag).all():
        key = canonical_tag_key(row.name)
        if key:
            groups.setdefault(key, []).append(row)
    for group in groups.values():
        if len(group) < 2:
            continue
        def _is_farsi_row(row):
            return any('\u0600' <= ch <= '\u06ff' for ch in str(row.name or ''))
        keep = max(group, key=lambda r: (_is_farsi_row(r), int(r.usage_count or 0), -int(r.id or 0)))
        for row in group:
            if row is keep or row.id in join_ids:
                continue
            db.delete(row)
            removed += 1
    if removed:
        db.flush()
    return removed


def purge_unused(db: Session) -> int:
    """Immediate purge (grace 0), kept for callers that want every unused row gone now."""
    return purge_unused_tags(db, 0.0)


def payload(row: Tag) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "slug": row.slug,
        "aliases": list(row.aliases or []),
        "usage_count": int(row.usage_count or 0),
        "approved": bool(row.approved),
    }


def popular(db: Session, *, limit: int = 40, q: str = "", include_pending: bool = False) -> list[Tag]:
    """The tag index: approved tags by usage, optionally filtered by a search word."""
    query = db.query(Tag)
    if not include_pending:
        query = query.filter(Tag.approved.is_(True))
    needle = str(q or "").strip()
    if needle:
        query = query.filter(func.lower(Tag.name).like(f"%{needle.lower()}%"))
    return query.order_by(Tag.usage_count.desc(), Tag.name.asc()).limit(max(1, min(limit, 2000))).all()


def listings_with_tag(db: Session, tag: Tag, *, kind: str = "", sort: str = "newest",
                      limit: int = 24, offset: int = 0) -> tuple[list[DownloadListing], int]:
    """Approved listings carrying one tag, filtered and paged the same way as /api/downloads.

    Tags live in a JSON column, so the filtered window is read first and then paged; the
    window is bounded, which is honest for a directory of this size and avoids a full scan.
    """
    from app.services.downloads import KIND_LABELS_FA

    key = tag_key(tag.name)
    aliases = {tag_key(alias) for alias in (tag.aliases or []) if tag_key(alias)}
    wanted = {key, *aliases}

    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC_STATUS)
    if kind in KIND_LABELS_FA:
        query = query.filter(DownloadListing.kind == kind)
    if sort == "rating":
        # Same order as /api/downloads?sort=rating so the tag page's select works the same.
        query = query.order_by(func.coalesce(DownloadListing.rating_avg, 0).desc(),
                               func.coalesce(DownloadListing.rating_count, 0).desc(),
                               (func.coalesce(DownloadListing.view_count, 0)
                                + func.coalesce(DownloadListing.download_count, 0)).desc(),
                               DownloadListing.published_at.desc().nullslast())
    elif sort == "popular":
        query = query.order_by((func.coalesce(DownloadListing.view_count, 0)
                                + func.coalesce(DownloadListing.download_count, 0)).desc(),
                               DownloadListing.published_at.desc().nullslast())
    elif sort == "title":
        query = query.order_by(DownloadListing.title.asc())
    else:
        query = query.order_by(DownloadListing.published_at.desc().nullslast(), DownloadListing.id.desc())

    rows = [row for row in query.limit(SCAN_LIMIT).all()
            if wanted & {tag_key(value) for value in (row.tags or [])}]
    total = len(rows)
    return rows[offset:offset + limit], total


def rewrite_listing_tags(db: Session, *, old_names: set[str], new_name: str | None,
                         also_pending: bool = True) -> int:
    """Replace a tag on every listing (rename, or the source side of a merge).

    ``new_name`` None removes the tag. Returns how many listings changed.
    """
    keys = {tag_key(name) for name in old_names if tag_key(name)}
    if not keys:
        return 0
    changed = 0
    for row in db.query(DownloadListing).limit(SCAN_LIMIT).all():
        touched = False
        for field in ("tags", "tags_pending") if also_pending else ("tags",):
            values = list(getattr(row, field) or [])
            if not any(tag_key(value) in keys for value in values):
                continue
            rebuilt: list[str] = []
            for value in values:
                if tag_key(value) in keys:
                    if new_name and new_name not in rebuilt:
                        rebuilt.append(new_name)
                elif value not in rebuilt:
                    rebuilt.append(value)
            setattr(row, field, rebuilt)
            touched = True
        if touched:
            changed += 1
    return changed


def clear_pending_for(db: Session, tag: Tag) -> int:
    """Move a now-approved tag from listings' pending list into their public tags."""
    keys = {tag_key(tag.name), *{tag_key(alias) for alias in (tag.aliases or []) if tag_key(alias)}}
    changed = 0
    for row in db.query(DownloadListing).limit(SCAN_LIMIT).all():
        pending = list(row.tags_pending or [])
        if not any(tag_key(value) in keys for value in pending):
            continue
        keep_pending: list[str] = []
        public = list(row.tags or [])
        for value in pending:
            if tag_key(value) in keys:
                if tag.name not in public:
                    public.append(tag.name)
            else:
                keep_pending.append(value)
        row.tags = public
        row.tags_pending = keep_pending
        changed += 1
    return changed


def merge_bilingual_listings(db: Session, *, dry_run: bool = False) -> dict:
    """Rewrite every listing's tags through dedupe_tags (Indie/ایندی -> one label).

    Registry rows that become unused are then merged/deleted by purge_unused_tags.
    Returns {"listings_changed", "tags_changed"}.
    """
    from app.services.downloads import recount_tags as _recount  # noqa: F401
    changed_listings = 0
    changed_tags = 0
    for row in db.query(DownloadListing).limit(SCAN_LIMIT).all():
        touched = False
        for field in ("tags", "tags_pending"):
            values = list(getattr(row, field) or [])
            if not values:
                continue
            merged = dedupe_tags(values)
            if merged != values:
                changed_tags += len(values) - len(merged) if len(merged) < len(values) else 0
                changed_listings += 0 if touched else 1
                touched = True
                if not dry_run:
                    setattr(row, field, merged)
    if changed_listings and not dry_run:
        db.flush()
        try:
            recount_tags(db, names=None, purge_grace_hours=0.0)
        except Exception:
            pass
    return {"listings_changed": changed_listings, "tags_changed": changed_tags, "dry_run": bool(dry_run)}

