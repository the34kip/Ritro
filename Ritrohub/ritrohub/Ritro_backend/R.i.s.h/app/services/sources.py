"""The registry of the downloads directory: source sites and client platforms.

The owner keeps one list in the admin panel with two kinds of row:

* ``source`` — a site a download comes from («از P30Day، گیم‌بانانا»). A listing points at
  1..6 of them through ``listing_sources``; the footer lists the active ones.
* ``client`` — a launcher, store or platform (Steam, Epic, Windows, Android, PlayStation).
  A listing points at 0..6 of them through ``listing_clients``; their logos sit under the
  cover, and each carries the ``platform`` token its editions are found by.

Name, logo and url always come from the registry row, never a copy on the listing, so a
renamed or re-logotyped entry renames everywhere. The listing's own legacy
``source_site_name/url/logo`` fields stay readable as the fallback for a listing that has
no join rows — that is how everything published before R1-lite13 still renders.

Nothing here invents a logo or a link. ``PLATFORM_CLIENT_SEED`` is names (and the platform
token) only; the owner adds the pictures themselves.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from sqlalchemy import func

from app.models import ListingClient, ListingSource, SourceSite

KIND_SOURCE = "source"
KIND_CLIENT = "client"
KINDS = (KIND_SOURCE, KIND_CLIENT)

# The well-known platforms, seeded once by migration 0051 as names only: no logo, no url.
# The owner uploads the marks into the same panel the source sites live in.
PLATFORM_CLIENT_SEED = (
    ("Windows", "pc"),
    ("Android", "android"),
    ("iOS", "ios"),
    ("Steam", "pc"),
    ("Epic", "pc"),
    ("PlayStation", "console"),
    ("Xbox", "console"),
    ("Nintendo", "console"),
    ("Linux", "linux"),
    ("macOS", "mac"),
)

MAX_LISTING_SOURCES = 6
MAX_LISTING_CLIENTS = 6


def _query(db, kind: str | None, active_only: bool):
    query = db.query(SourceSite)
    if kind in KINDS:
        query = query.filter(SourceSite.kind == kind)
    if active_only:
        query = query.filter(SourceSite.is_active.is_(True))
    return query.order_by(SourceSite.sort_order.asc(), SourceSite.name.asc())


def active_sources(db, *, kind: str | None = KIND_SOURCE, limit: int = 120) -> list[SourceSite]:
    return _query(db, kind, True).limit(max(1, min(limit, 300))).all()


def all_sources(db, *, kind: str | None = None, limit: int = 500) -> list[SourceSite]:
    return _query(db, kind, False).limit(max(1, min(limit, 1000))).all()


def source_map(db) -> dict[int, SourceSite]:
    """Id -> row for every registry row of either kind, in one query.

    Endpoints that resolve many listings fetch this once and pass it down; the ids of the
    two kinds never collide because they share one table.
    """
    return {row.id: row for row in all_sources(db, limit=1000)}


def public_payload(row: SourceSite) -> dict:
    return {"id": row.id, "name": row.name, "url": row.url or "", "logo": row.logo or "",
            "kind": row.kind or KIND_SOURCE, "platform": row.platform or ""}


def admin_payload(row: SourceSite) -> dict:
    out = public_payload(row)
    out.update({"sort_order": row.sort_order or 0, "is_active": bool(row.is_active),
                "created_at": row.created_at.isoformat() if row.created_at else None})
    return out


def resolve(row, registry: dict[int, SourceSite]) -> dict:
    """The one legacy source a listing shows when it has no registry sources.

    A listing saved before ``listing_sources`` existed keeps its own name/url/logo, and if
    it pointed at a registry row by id that row still wins — as long as it really is a
    source and not a client.
    """
    source = registry.get(row.source_id) if getattr(row, "source_id", None) else None
    if source is not None and (source.kind or KIND_SOURCE) != KIND_CLIENT:
        return {"source_id": source.id, "source_site_name": source.name,
                "source_site_url": source.url or "", "source_site_logo": source.logo or "",
                "source_from_registry": True}
    return {"source_id": None, "source_site_name": row.source_site_name or "",
            "source_site_url": row.source_site_url or "", "source_site_logo": row.source_site_logo or "",
            "source_from_registry": False}


def _link_rows(db, model, listing_ids) -> dict[int, list[int]]:
    """listing id -> registry ids, ordered, for the join table of one kind."""
    ids = [int(value) for value in listing_ids]
    if not ids:
        return {}
    out: dict[int, list[int]] = {}
    for row in (db.query(model)
                  .filter(model.listing_id.in_(ids))
                  .order_by(model.sort_order.asc(), model.id.asc()).all()):
        out.setdefault(row.listing_id, []).append(row.source_id)
    return out


def _payloads(ids: list[int], registry: dict[int, SourceSite], *, kind: str) -> list[dict]:
    items = []
    for source_id in ids:
        row = registry.get(int(source_id))
        if row is None:
            # A registry row an owner deleted: the join row is gone with it (ON DELETE
            # CASCADE), so this only happens on a stale map. Skip rather than show a hole.
            continue
        if (row.kind or KIND_SOURCE) != kind:
            continue
        items.append({"id": row.id, "name": row.name, "url": row.url or "",
                      "logo": row.logo or "", "platform": row.platform or ""})
    return items


def sources_lists(db, listing_ids, registry: dict[int, SourceSite]) -> dict[int, list[dict]]:
    """listing id -> its source sites, resolved, for a whole page of cards."""
    links = _link_rows(db, ListingSource, listing_ids)
    return {listing_id: _payloads(ids, registry, kind=KIND_SOURCE)
            for listing_id, ids in links.items()}


def clients_lists(db, listing_ids, registry: dict[int, SourceSite]) -> dict[int, list[dict]]:
    """listing id -> its client/platform logos, resolved, for a whole page of cards."""
    links = _link_rows(db, ListingClient, listing_ids)
    return {listing_id: _payloads(ids, registry, kind=KIND_CLIENT)
            for listing_id, ids in links.items()}


def listing_sources(db, listing_id: int, registry: dict[int, SourceSite]) -> list[dict]:
    return _payloads(_link_rows(db, ListingSource, [listing_id]).get(int(listing_id), []),
                     registry, kind=KIND_SOURCE)


def listing_clients(db, listing_id: int, registry: dict[int, SourceSite]) -> list[dict]:
    return _payloads(_link_rows(db, ListingClient, [listing_id]).get(int(listing_id), []),
                     registry, kind=KIND_CLIENT)


def check_registry_ids(db, ids, *, kind: str, limit: int, field: str) -> list[SourceSite]:
    """Resolve ordered ids to registry rows of one kind, or refuse with a plain message.

    Used by the listing save path: an id that does not exist, points at the other kind, or
    repeats is a 422 the panel can show, never a silent drop.
    """
    from app.services.downloads import DownloadValidationError

    if ids is None:
        return []
    if not isinstance(ids, (list, tuple)):
        raise DownloadValidationError(field, "این فهرست باید شمارهٔ ردیف‌های فهرست باشد.")
    wanted: list[int] = []
    for raw in ids:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            raise DownloadValidationError(field, "شناسهٔ انتخاب‌شده معتبر نیست.") from None
        if value in wanted:
            continue
        wanted.append(value)
    if len(wanted) > limit:
        raise DownloadValidationError(field, f"حداکثر {limit} مورد را می‌شود انتخاب کرد.")
    rows = {row.id: row for row in db.query(SourceSite).filter(SourceSite.id.in_(wanted)).all()} if wanted else {}
    out: list[SourceSite] = []
    for value in wanted:
        row = rows.get(value)
        if row is None:
            raise DownloadValidationError(field, "یکی از انتخاب‌ها در فهرست پیدا نشد.")
        if (row.kind or KIND_SOURCE) != kind:
            label = "سایت منبع" if kind == KIND_SOURCE else "کلاینت"
            raise DownloadValidationError(field, f"این ردیف {label} نیست؛ از تب درست انتخاب کن.")
        out.append(row)
    return out


def set_links(db, model, listing_id: int, rows: list[SourceSite]) -> None:
    """Replace one listing's links of a kind with exactly these rows, in this order."""
    db.query(model).filter(model.listing_id == listing_id).delete(synchronize_session=False)
    for index, row in enumerate(rows):
        db.add(model(listing_id=listing_id, source_id=row.id, sort_order=index))


def source_url_key(url) -> str:
    """Lower-cased host + path (no scheme, www, query, fragment or trailing slash)."""
    text = str(url or "").strip()
    if not text:
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return text.lower().rstrip("/")
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parts.path or "/").rstrip("/") or "/"
    if not host:
        return ""
    return f"{host}{path}".lower()


def resolve_or_create_source(db, name: str, url: str = ""):
    """Find a source site by name or url, or create it; never duplicates either.

    The name is matched case-insensitively (same as before); when no name matches, a
    registry source with the same url (host + path) is reused instead of adding a
    second row under another spelling. An existing row with an empty url gets the new
    url filled in; a url or name the owner already set is never overwritten.
    """
    clean_name = " ".join(str(name or "").split())[:120] or "منبع"
    if len(clean_name) < 2:
        clean_name = clean_name + " منبع"
    clean_url = str(url or "").strip()[:1024]
    row = (db.query(SourceSite)
             .filter(func.lower(SourceSite.name) == clean_name.lower(),
                     SourceSite.kind == KIND_SOURCE).first())
    if row is None and clean_url:
        key = source_url_key(clean_url)
        if key:
            for candidate in (db.query(SourceSite)
                                .filter(SourceSite.kind == KIND_SOURCE)
                                .limit(1000).all()):
                if source_url_key(candidate.url) == key:
                    row = candidate
                    break
    if row is not None:
        if clean_url and not str(row.url or "").strip():
            row.url = clean_url
            db.flush()
        return row
    next_order = (db.query(func.max(SourceSite.sort_order)).scalar() or 0) + 1
    row = SourceSite(name=clean_name, url=clean_url, logo="", kind=KIND_SOURCE,
                     platform="", sort_order=next_order, is_active=True)
    db.add(row)
    db.flush()
    return row


def seed_platform_clients(db) -> int:
    """Create the missing platform client rows, names and platform tokens only.

    Idempotent: a name that already exists in the registry is left exactly as the owner
    left it (including its logo and link), and nothing is created twice.
    """
    existing = {row.name.strip().lower() for row in db.query(SourceSite.name).all()}
    order = (db.query(SourceSite.sort_order).order_by(SourceSite.sort_order.desc()).first() or (0,))[0] or 0
    created = 0
    for name, platform in PLATFORM_CLIENT_SEED:
        if name.strip().lower() in existing:
            continue
        order += 1
        db.add(SourceSite(name=name, url="", logo="", kind=KIND_CLIENT, platform=platform,
                          sort_order=order, is_active=True))
        existing.add(name.strip().lower())
        created += 1
    return created
