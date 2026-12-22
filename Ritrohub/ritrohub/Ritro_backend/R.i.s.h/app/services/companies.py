"""The companies / publishers registry («شرکت‌ها و ناشران»).

One row per studio or publisher.  A listing points at one row through
``download_listings.company_id``; the legacy JSON ``companies`` list on the listing stays
in step with it (first item is the linked company) so old cards, share cards and the
feedback/search helpers keep working without a second reading path.

The slug is built in one pure function (``company_slug``) so the admin form, the public
``/company/<slug>`` page and the API can never disagree.  It mirrors the tag slug rule:
Persian letters are kept, ZWNJ becomes a dash, Latin is lowercased, everything else is a
dash, two or more dashes collapse and the result is at most 80 characters.
"""
from __future__ import annotations

import secrets
import unicodedata
from urllib.parse import quote_plus, urlsplit


SLUG_LIMIT = 80


def company_slug(name: str | None) -> str:
    """The URL part of a company: «Electronic Arts» -> ``electronic-arts``.

    Persian is kept (``یوبی‌سافت`` -> ``یوبی-سافت``), case is folded, punctuation and
    spaces become single dashes.  An empty or punctuation-only name still yields a usable
    token rather than an empty segment.
    """
    text = unicodedata.normalize("NFKC", str(name or "")).strip()
    text = text.replace("\u200c", "-").lower()
    out: list[str] = []
    for ch in text:
        if ch.isalnum() or ch in {"-", "_"}:
            out.append(ch)
        elif "\u0600" <= ch <= "\u06ff":
            out.append(ch)
        else:
            out.append("-")
    slug = "".join(out)
    while "--" in slug:
        slug = slug.replace("--", "-")
    slug = slug.strip("-_")[:SLUG_LIMIT].strip("-_")
    return slug or "company"


def unique_slug(db, name: str, *, exclude_id: int | None = None) -> str:
    """A slug no other company holds; a collision gets a short random suffix."""
    from app.models import Company
    base = company_slug(name)
    candidate = base
    for _ in range(8):
        query = db.query(Company.id).filter(Company.slug == candidate)
        if exclude_id is not None:
            query = query.filter(Company.id != int(exclude_id))
        if query.first() is None:
            return candidate
        candidate = f"{base[:SLUG_LIMIT - 8]}-{secrets.token_hex(3)}"
    return f"{base[:SLUG_LIMIT - 12]}-{secrets.token_hex(6)}"


def find_by_name(db, name: str):
    """Case-insensitive exact match by name or English name."""
    from app.models import Company
    value = unicodedata.normalize("NFC", str(name or "")).strip()
    if not value:
        return None
    lowered = value.lower()
    for row in db.query(Company).limit(2000).all():
        if (row.name or "").strip().lower() == lowered:
            return row
        if row.name_en and row.name_en.strip().lower() == lowered:
            return row
    return None


def resolve_or_create(db, name: str, *, logo: str = "", url: str = "",
                      name_en: str = ""):
    """Find a company by its typed name, or create it (the panel's search+create)."""
    from app.models import Company
    clean_name = unicodedata.normalize("NFC", str(name or "")).strip()[:80]
    if not clean_name:
        return None
    row = find_by_name(db, clean_name)
    if row is None:
        row = find_by_url(db, url)
    if row is None:
        row = Company(
            slug=unique_slug(db, clean_name),
            name=clean_name,
            name_en=(str(name_en or "").strip()[:80] or None),
            logo=(str(logo or "").strip()[:1024] or None),
            url=(str(url or "").strip()[:1024] or None),
        )
        db.add(row)
        db.flush()
    else:
        changed = False
        if logo and not (row.logo or "").strip():
            row.logo = str(logo).strip()[:1024]
            changed = True
        if url and not (row.url or "").strip():
            row.url = str(url).strip()[:1024]
            changed = True
        if name_en and not (row.name_en or "").strip():
            row.name_en = str(name_en).strip()[:80]
            changed = True
        if changed:
            db.flush()
    return row


def _url_key(value) -> str:
    """Lower-cased URL without scheme, www, query, fragment or trailing slash."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return text.lower().rstrip("/")
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parts.path or "").rstrip("/")
    if not host:
        return text.lower().rstrip("/")
    return f"{host}{path}".lower()


def find_by_url(db, url: str):
    """An existing company with the same url (scheme/www/trailing slash ignored)."""
    from app.models import Company
    key = _url_key(url)
    if not key:
        return None
    for row in db.query(Company).filter(Company.url.isnot(None)).limit(2000).all():
        if _url_key(row.url) == key:
            return row
    return None


STEAM_SEARCH_URL = "https://store.steampowered.com/search/"
STEAM_COMPANY_ROLES = (("developers", "developer"), ("publishers", "publisher"))
# Hosts a company logo may be hot-linked from without storing the image on this server.
STEAM_IMAGE_HOSTS = (
    "media.steampowered.com", "steamcommunity.com", "steampowered.com",
    "cloudflare.steamstatic.com", "steamstatic.com", "akamaihd.net",
)


def steam_image_url(value) -> str:
    """A trusted Steam CDN image URL (http upgraded to https), else ``""``.

    The owner's rule for company logos is the same as achievement icons: keep the URL
    and never copy the image onto this server. An http media.steampowered.com address is
    accepted and stored as https.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("//"):
        text = "https:" + text
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in {"http", "https"}:
        return ""
    host = (parts.hostname or "").lower()
    if not host or not any(host == allowed or host.endswith("." + allowed)
                           for allowed in STEAM_IMAGE_HOSTS):
        return ""
    rebuilt = f"https://{parts.netloc}{parts.path or ''}"
    if parts.query:
        rebuilt = f"{rebuilt}?{parts.query}"
    return rebuilt[:1024]


def steam_company_url(name: str, role: str = "developer") -> str:
    """Steam's own list of games by this developer or publisher."""
    key = "publisher" if str(role or "").strip().lower() == "publisher" else "developer"
    return f"{STEAM_SEARCH_URL}?{key}={quote_plus(str(name or '').strip())}"


LOGO_MIN_WIDTH = 200
LOGO_MIN_HEIGHT = 100
LOGO_MIN_AREA = 30000
_LOGO_BAD_URL_PARTS = ("placeholder", "noimage", "no-image", "no_image", "default_logo",
                       "blank.", "spacer.", "pixel.")


def logo_quality_ok(data: bytes) -> bool:
    """Whether image bytes make a usable company logo.

    Rejects tiny images, near-black / low-contrast pictures, blank or fully transparent
    stand-ins (the owner's rule: a bad logo is left empty and the site draws a letter
    tile instead).
    """
    if not data or len(data) < 100:
        return False
    try:
        from io import BytesIO
        from PIL import Image
        image = Image.open(BytesIO(data))
        image.load()
    except Exception:
        return False
    try:
        width, height = image.size
        if width < LOGO_MIN_WIDTH or height < LOGO_MIN_HEIGHT or width * height < LOGO_MIN_AREA:
            return False
        thumb = image.convert("RGBA")
        thumb.thumbnail((200, 200))
        pixels = list(thumb.getdata())
    except Exception:
        return False
    opaque = [(r, g, b) for (r, g, b, a) in pixels if a > 16]
    if len(opaque) < max(16, int(len(pixels) * 0.03)):
        return False  # empty / fully transparent placeholder
    lums = [0.299 * r + 0.587 * g + 0.114 * b for (r, g, b) in opaque]
    mean = sum(lums) / len(lums)
    variance = sum((value - mean) ** 2 for value in lums) / len(lums)
    std = variance ** 0.5
    if std < 8:
        return False  # a flat single-colour block (also catches blank white/black)
    if mean < 32 and std < 26:
        return False  # near-black, low contrast
    return True


def _logo_url_ok(url: str) -> bool:
    safe = steam_image_url(url)
    if not safe:
        return ""
    low = safe.lower()
    if any(part in low for part in _LOGO_BAD_URL_PARTS):
        return ""
    return safe


def fetch_logo_bytes(url: str) -> bytes | None:
    """Best-effort read of one Steam CDN image for quality checking (never stored)."""
    try:
        from app.services import steam_import
        return steam_import.http_get(url, timeout=8)
    except Exception:
        return None


def _steam_company_logo(data: dict, role: str, name: str, *,
                        fetch=None) -> str:
    """The best usable logo URL for a company from a Steam lookup.

    Candidate order: an explicit per-role logo (``developer_logo``/``publisher_logo`` or
    a ``developer_logos``/``company_logos`` map keyed by company name), then for the
    developer the app's own Steam art at its largest size (``capsule_imagev5``, the
    616x353 capsule; then ``header_image`` 460x215; then the transparent game
    ``logo_url``; the tiny 231x87 ``capsule_image`` last). The publisher gets no borrowed
    game art. With ``fetch(url) -> bytes | None`` each candidate is downloaded and
    checked by ``logo_quality_ok`` so tiny, near-black, low-contrast or placeholder
    images are skipped; when nothing passes the logo is left empty.
    """
    raw_candidates: list[str] = []
    for key in (f"{role}_logos", "company_logos"):
        mapping = data.get(key)
        if isinstance(mapping, dict):
            raw_candidates.append(mapping.get(name) or mapping.get(name.casefold()) or "")
    for key in (f"{role}_logo", "company_logo"):
        raw_candidates.append(data.get(key) or "")
    if role == "developer":
        for key in ("capsule_imagev5", "header_image", "logo_url", "capsule_image"):
            raw_candidates.append(data.get(key) or "")
    seen: set[str] = set()
    for candidate in raw_candidates:
        url = _logo_url_ok(candidate)
        if not url or url in seen:
            continue
        seen.add(url)
        if fetch is None:
            return url
        try:
            payload = fetch(url)
        except Exception:
            payload = None
        if payload and logo_quality_ok(payload):
            return url
    return ""


def steam_company_entries(lookup: dict | None, *, limit: int = 2,
                          fetch=None) -> list[dict]:
    """Developer then publisher from a Steam lookup, one entry per name.

    Each entry carries the name, Steam's search URL for that company and a Steam CDN
    logo URL when the lookup has a good one (stored as the company's ``logo`` URL,
    never downloaded). Names are deduplicated case-insensitively (a studio that is both
    developer and publisher appears once, with its developer link and logo). Passing
    ``fetch`` verifies each logo's size and pixels before it is picked.
    """
    data = lookup if isinstance(lookup, dict) else {}
    cap = max(1, int(limit or 2))
    out: list[dict] = []
    seen: set[str] = set()
    for list_key, role in STEAM_COMPANY_ROLES:
        values = data.get(list_key) or []
        if isinstance(values, str):
            values = [values]
        for raw in values:
            name = unicodedata.normalize("NFC", " ".join(str(raw or "").split())).strip()[:80]
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            out.append({"name": name, "url": steam_company_url(name, role),
                        "logo": _steam_company_logo(data, role, name, fetch=fetch),
                        "role": role})
            if len(out) >= cap:
                return out
    return out


def ensure_steam_companies(db, lookup: dict | None = None, *,
                           entries: list[dict] | None = None, limit: int = 2,
                           fetch=None) -> list:
    """Create or reuse the company rows for a Steam lookup, developer then publisher."""
    items = list(entries) if entries is not None else steam_company_entries(
        lookup, limit=limit, fetch=fetch)
    rows = []
    seen_ids: set[int] = set()
    for item in items:
        row = resolve_or_create(db, item.get("name"), logo=item.get("logo") or "",
                                url=item.get("url") or "")
        if row is None or row.id in seen_ids:
            continue
        seen_ids.add(row.id)
        rows.append(row)
    return rows


def ensure_for_listing(db, row, company_id=None, company_name=""):
    from app.models import Company
    """Attach the chosen registry company to a listing and mirror it into ``companies``.

    Precedence: an explicit ``company_id``, then a typed ``company_name`` (created when it
    is new), then the first entry of the legacy JSON ``companies`` list.  Returns the
    linked row, or ``None`` when the listing has no company.
    """
    chosen: Company | None = None
    if company_id not in (None, "", 0, "0"):
        try:
            chosen = db.get(Company, int(company_id))
        except (TypeError, ValueError):
            chosen = None
        if chosen is None:
            from app.services.downloads import DownloadValidationError
            raise DownloadValidationError("company_id", "این شرکت در فهرست پیدا نشد.")
    elif str(company_name or "").strip():
        legacy_logo = ""
        for item in (getattr(row, "companies", None) or []):
            if isinstance(item, dict) and str(item.get("logo") or "").strip():
                legacy_logo = str(item.get("logo")).strip()
                break
        chosen = resolve_or_create(db, company_name, logo=legacy_logo)
    else:
        # A legacy save that only carries the JSON list still gets a registry row so the
        # company page exists for it after the next edit.
        for item in (getattr(row, "companies", None) or []):
            if isinstance(item, dict) and str(item.get("name") or "").strip():
                chosen = resolve_or_create(db, str(item.get("name")), logo=str(item.get("logo") or ""))
                break
    if chosen is None:
        row.company_id = None
        return None
    listing_companies = []
    for item in (getattr(row, "companies", None) or []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name or name.lower() == (chosen.name or "").strip().lower():
            continue
        listing_companies.append({"name": name, "logo": str(item.get("logo") or "").strip()})
    row.company_id = chosen.id
    row.companies = [{"name": chosen.name, "logo": chosen.logo or ""}] + listing_companies[:2]
    return chosen


def public_company(row, *, listing_count: int | None = None) -> dict:
    out = {
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "name_en": row.name_en or "",
        "logo": row.logo or "",
        "url": row.url or "",
        "url_path": f"/company/{row.slug}",
    }
    if listing_count is not None:
        out["listings_count"] = int(listing_count)
    return out
