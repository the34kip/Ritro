"""GameBanana import logic (release 54).

The pure helpers at the top decide everything text-shaped (title normalisation, matching a
site game, deriving tags, the summary/description/body split, download-part labels) and
carry no database import, so they are unit-tested without SQLAlchemy or a FastAPI app.

``import_mod_record`` is the one write path behind ``POST /api/admin/import/mod``:

* normalises and validates the payload with the same rules as the admin publishing panel;
* matches the game by normalised title/slug against an approved game listing and links it
  through ``game_listing_id``;
* translates ``description_en`` with ``app.services.translate`` when ``description_fa`` is
  empty (the changelog section is never translated);
* mirrors the images through the existing image mirror (the first mirrored image is the
  cover);
* stores one download part per file, the first labelled «فایل اصلی»;
* attaches the GameBanana source row from the registry (creating it once if missing);
* deduplicates by ``source_url``: an existing import updates that listing's files, version,
  description, tags and images instead of creating a second one;
* never publishes unless the caller explicitly asked for ``publish=True`` (drafts stay
  ``pending`` and land in /admin/drafts for the admin's one look).
"""
from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata
from datetime import datetime, timezone

from app.services.downloads import (
    DownloadValidationError,
    normalize_tags,
    unique_slug,
    validate_listing_payload,
    validate_url,
)

KIND_LABELS_FA = {"mod": "مود", "tool": "ابزار"}
PART_LABEL_MAIN = "فایل اصلی"
GAME_KINDS = ("game", "featured")
SOURCE_NAME_FA = "گیم‌بانانا"
SOURCE_URL = "https://gamebanana.com/"
_TAG_RE = re.compile(r"^[\w\u0600-\u06FF#+\-.\u200c ]{1,30}$", re.UNICODE)
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "with", "at", "by",
    "from", "v", "vs", "version", "mod", "mods", "patch", "update", "updates", "fix",
    "addon", "add-on", "دانلود", "بازی", "مود", "فارسی‌ساز", "فارسی ساز", "برای", "کامپیوتر",
    "ویندوز", "رایگان",
}
_PERSIAN_DIGIT_CHARS = "۰۱۲۳۴۵۶۷۸۹"


def _fa_digits(value: int) -> str:
    text = str(value)
    return "".join(_PERSIAN_DIGIT_CHARS[int(ch)] if ch.isdigit() else ch for ch in text)


def _val(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def normalize_title(text) -> str:
    """Comparing key for a game or mod title (case, Persian variants, punctuation, boilerplate)."""
    value = unicodedata.normalize("NFKC", str(text or "")).strip().lower()
    value = value.translate(_PERSIAN_DIGITS)
    value = value.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    for phrase in ("دانلود بازی", "دانلود مود", "دانلود فارسی ساز", "دانلود فارسی‌ساز",
                   "دانلود", "برای کامپیوتر", "برای کامپیوتر", "برای ویندوز"):
        value = value.replace(phrase, " ")
    value = re.sub(r"[^\w\u0600-\u06FF]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _row_field(row, key):
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


def match_game_row(rows, game_title="", game_slug=""):
    """Pick the approved game listing matching ``game_title`` / ``game_slug``, or None.

    Order: exact normalised title, exact slug, then a unique containment match (so
    «Deadlock» finds «دانلود بازی Deadlock برای کامپیوتر»). The matched row itself is
    returned (dict or ORM object — whatever the caller passed in).
    """
    title_key = normalize_title(game_title)
    slug_key = str(game_slug or "").strip().lower().strip("/")
    if not title_key and not slug_key:
        return None
    candidates = []
    for row in rows or []:
        row_slug = str(_row_field(row, "slug") or "").strip().lower()
        row_title_key = normalize_title(_row_field(row, "title"))
        if slug_key and row_slug == slug_key:
            return row
        if title_key and row_title_key == title_key:
            return row
        if title_key and row_title_key and (title_key in row_title_key or row_title_key in title_key):
            candidates.append((abs(len(row_title_key) - len(title_key)), row))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
        return None
    return candidates[0][1]


def derive_tags(title, game_title="", kind="mod", extra=None) -> list[str]:
    """Tags from the mod name (and the game's title), validated by the site's tag rules."""
    out: list[str] = []
    seen: set[str] = set()

    def add(raw: str) -> None:
        tag = re.sub(r"\s+", " ", str(raw or "").strip())[:30].strip()
        if not tag or not _TAG_RE.match(tag):
            return
        key = tag.lower()
        if key in seen:
            return
        seen.add(key)
        out.append(tag)

    words = [w for w in re.split(r"[\s/\\|,:;!?()\[\]{}«»\"']+", str(title or "")) if w]
    for word in words:
        cleaned = word.strip(".-_")
        if len(cleaned) < 2 or cleaned.lower() in _STOPWORDS:
            continue
        add(cleaned)
    add(str(game_title or "").strip())
    add(KIND_LABELS_FA.get(str(kind or "mod"), "مود"))
    for item in (extra or []):
        add(str(item))
    return out[:12]


def summary_from_text(text, max_len: int = 240) -> str:
    value = " ".join(str(text or "").split())
    if len(value) <= max_len:
        return value
    cut = value[:max_len]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(".,;:") + "…"


def description_from_text(text, max_len: int = 600) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    first = re.split(r"\n\s*\n", value, maxsplit=1)[0].strip()
    first = " ".join(first.split())
    return summary_from_text(first, max_len)


def ensure_body(text, title, min_len: int = 20) -> str:
    body = str(text or "").strip()
    if len(body) >= min_len:
        return body
    combined = body or str(title or "")
    if len(combined) < min_len:
        combined = (str(title or "").strip() + "\n\n" + combined).strip()
    if len(combined) < min_len:
        combined = (combined + " " * (min_len - len(combined)) + "— RitroHub").strip()
    return combined


def part_label(index: int) -> str:
    """The first file is «فایل اصلی»; extra files are «فایل اصلی ۲», «فایل اصلی ۳»…"""
    if index <= 1:
        return PART_LABEL_MAIN
    return f"{PART_LABEL_MAIN} {_fa_digits(index)}"


def human_size(num) -> str:
    try:
        value = float(num or 0)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    if value >= 1024 ** 3:
        return f"{value / 1024 ** 3:.1f}GB".replace(".0GB", "GB")
    if value >= 1024 ** 2:
        return f"{value / 1024 ** 2:.1f}MB".replace(".0MB", "MB")
    if value >= 1024:
        return f"{round(value / 1024)}KB"
    return f"{int(value)}B"


def file_format_from_files(files) -> str:
    for item in files or []:
        name = str(_val(item, "name", "") or _val(item, "url", "") or "")
        name = name.split("?", 1)[0]
        if "." in name:
            ext = name.rsplit(".", 1)[-1].strip().lower()
            if 1 <= len(ext) <= 5 and ext.isalnum():
                return ext.upper()
    return ""


def build_download_parts(files) -> list[dict]:
    """One part per file, URL validated with the same rule as the admin panel."""
    parts: list[dict] = []
    for item in files or []:
        url = str(_val(item, "url", "") or "").strip()
        if not url:
            continue
        parts.append({"label": part_label(len(parts) + 1),
                      "url": validate_url(url, field="download_parts")})
    return parts


def source_url_hash(source_url: str) -> str:
    cleaned = str(source_url or "").strip().rstrip("/")
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def resolve_description(description_en, description_fa) -> tuple[str, bool, str]:
    """Return (Persian text, translated?, warning). The changelog is never translated."""
    fa = str(description_fa or "").strip()
    if fa:
        return fa, True, ""
    en = str(description_en or "").strip()
    if not en:
        return "", False, ""
    try:
        from app.services import translate as translate_service
        return translate_service.translate_description(en), True, ""
    except Exception as error:
        message = str(error) or "ترجمه انجام نشد."
        return en, False, message


def build_listing_fields(*, title, kind="mod", body_text, images, files, game_title="",
                         game_row=None, author="", version="", tags=None,
                         source_name=SOURCE_NAME_FA, source_url=SOURCE_URL) -> dict:
    """Assemble the raw dict that validate_listing_payload checks."""
    game_name = str(_row_field(game_row, "title") or game_title or "")
    clean_tags = tags if tags else derive_tags(title, game_name, kind)
    parts = build_download_parts(files)
    full_size = 0
    for item in files or []:
        try:
            full_size += int(_val(item, "size", 0) or 0)
        except (TypeError, ValueError):
            continue
    body = ensure_body(body_text, title)
    return {
        "title": str(title or "").strip()[:120],
        "kind": kind,
        "summary": summary_from_text(body),
        "description": description_from_text(body),
        "body": body[:20000],
        "contributor_name": str(author or "").strip()[:80],
        "source_site_name": source_name,
        "source_site_url": source_url,
        "source_site_logo": "",
        "images": list(images or [])[:12],
        "download_parts": parts,
        "tags": clean_tags,
        "file_size_label": human_size(full_size),
        "file_format": file_format_from_files(files),
        "version": str(version or "").strip()[:40],
        "requirements_min": "",
        "requirements_recommended": "",
        "companies": [],
        "archive_password": "",
        "video_url": "",
    }


# --- database write path ---------------------------------------------------------------

def _game_rows(db):
    from app.models import DownloadListing
    return (db.query(DownloadListing)
              .filter(DownloadListing.status == "approved",
                      DownloadListing.kind.in_(GAME_KINDS))
              .order_by(DownloadListing.id.desc()).limit(500).all())


SOURCE_REGISTRY = {
    "gamebanana": (SOURCE_NAME_FA, SOURCE_URL, ("gamebanana", "گیمبانانا", "گیم‌بانانا")),
    "github": ("گیت‌هاب", "https://github.com/", ("github", "گیت‌هاب", "گیت هاب")),
    "official": ("سایت رسمی", "", ("سایت رسمی", "official")),
}


def ensure_source_row(db, source: str = "gamebanana"):
    """The registry source for this import (GameBanana by default); created once, reused."""
    from app.models import SourceSite
    key = str(source or "gamebanana").strip().lower()
    if key not in SOURCE_REGISTRY:
        key = "gamebanana"
    display, url, hints = SOURCE_REGISTRY[key]
    rows = db.query(SourceSite).filter(SourceSite.kind == "source").all()
    for row in rows:
        name = normalize_title(row.name).replace(" ", "")
        row_url = str(row.url or "").lower()
        if key == "gamebanana":
            if "gamebanana" in row_url or "گیمبانانا" in name or "گیم‌بانانا" in str(row.name or ""):
                return row
        elif any(hint.lower().replace(" ", "") in name for hint in hints) or (
                url and row_url.rstrip("/") == url.rstrip("/")):
            return row
    order = (db.query(SourceSite.sort_order).order_by(SourceSite.sort_order.desc()).first() or (0,))[0] or 0
    row = SourceSite(kind="source", name=display, url=url, logo="",
                     sort_order=order + 1, is_active=True)
    db.add(row)
    db.flush()
    return row


def import_mod_record(db, payload, actor, request=None):
    """Create or update one listing from a GameBanana import payload.

    Returns a plain dict for the API: ``{id, slug, url, action, status, game_listing_id,
    translated, warning}``. Raises ``DownloadValidationError`` (field/message) on bad data.
    """
    from app.models import DownloadListing, ListingSource, ModImport
    from app.services import image_mirror, patches as patch_service
    from app.services import telegram_channel
    from app.services import urls as site_urls
    from app.services.accounts import audit
    from app.services.tags import recount_tags, register_tags

    title = str(_val(payload, "title", "") or "").strip()
    if len(title) < 3:
        raise DownloadValidationError("title", "عنوان باید حداقل ۳ کاراکتر باشد.")
    kind = str(_val(payload, "kind", "mod") or "mod").strip().lower()
    if kind not in ("mod", "tool"):
        kind = "mod"
    source = str(_val(payload, "source", "gamebanana") or "gamebanana").strip().lower()[:32]
    source_url = validate_url(str(_val(payload, "source_url", "") or "").strip(),
                              field="source_url", allow_path_file=False)
    game_title = str(_val(payload, "game_title", "") or "").strip()
    game_slug = str(_val(payload, "game_slug", "") or "").strip()
    author = str(_val(payload, "author", "") or "").strip()[:120]
    version = str(_val(payload, "version", "") or "").strip()[:40]
    updated_at = str(_val(payload, "updated_at", "") or "").strip()
    if not version and updated_at:
        version = updated_at[:10]
    files_raw = list(_val(payload, "files", []) or [])
    images_raw = [str(u).strip() for u in (_val(payload, "images", []) or []) if str(u).strip()]
    tags_extra = [str(t).strip() for t in (_val(payload, "tags", []) or []) if str(t).strip()]
    publish = bool(_val(payload, "publish", False))

    translated_text, translated, warning = resolve_description(
        _val(payload, "description_en", ""), _val(payload, "description_fa", ""))
    mirrored = image_mirror.mirror_urls(images_raw) if images_raw else []

    game_row = match_game_row(_game_rows(db), game_title, game_slug)
    game_id = game_row.id if game_row is not None else None
    game_name = str(_row_field(game_row, "title") or game_title or "")

    fields = build_listing_fields(
        title=title, kind=kind, body_text=translated_text, images=mirrored,
        files=files_raw, game_title=game_name, game_row=game_row, author=author,
        version=version, tags=derive_tags(title, game_name, kind, tags_extra),
    )
    clean = validate_listing_payload(fields, require_parts=False)
    if not clean["body"]:
        clean["body"] = ensure_body(translated_text, title)
    public_tags, pending_tags = register_tags(
        db, clean.get("tags") or [], created_by=getattr(actor, "id", None), auto_approve=True)
    clean["tags"] = public_tags
    clean["tags_pending"] = pending_tags

    source_row = ensure_source_row(db, source)
    clean["source_id"] = source_row.id
    clean["source_site_name"] = source_row.name
    clean["source_site_url"] = source_row.url or source_url
    clean["source_site_logo"] = source_row.logo or ""
    if game_id:
        clean["game_listing_id"] = game_id

    key_hash = source_url_hash(source_url)
    record = (db.query(ModImport)
                .filter(ModImport.source_url_hash == key_hash)
                .first())
    existing = None
    if record is not None and record.listing_id:
        existing = db.get(DownloadListing, int(record.listing_id))

    now = datetime.now(timezone.utc)
    telegram_queued = False
    action = "created"
    row = existing
    previous_tags: list[str] = []
    previous_images: list[str] = []
    if row is not None:
        action = "updated"
        previous_tags = list(row.tags or []) + list(row.tags_pending or [])
        previous_images = list(row.images or [])
        row.title = clean["title"]
        row.summary = clean["summary"]
        row.description = clean["description"]
        row.body = clean["body"]
        row.contributor_name = clean["contributor_name"] or row.contributor_name
        row.file_size_label = clean["file_size_label"] or row.file_size_label
        row.file_format = clean["file_format"] or (row.file_format or "")
        if clean["version"]:
            row.version = clean["version"]
        if clean["download_parts"]:
            row.download_parts = clean["download_parts"]
        if clean["images"]:
            row.images = clean["images"]
        row.tags = clean["tags"]
        row.tags_pending = clean["tags_pending"]
        if game_id:
            row.game_listing_id = game_id
        row.source_id = clean["source_id"]
        row.source_site_name = clean["source_site_name"]
        row.source_site_url = clean["source_site_url"]
        row.source_site_logo = clean["source_site_logo"]
        # Keep other source sites an admin added; append GameBanana when missing.
        linked = [int(sid) for (sid,) in db.query(ListingSource.source_id)
                    .filter(ListingSource.listing_id == row.id).all()]
        if source_row.id not in linked:
            db.add(ListingSource(listing_id=row.id, source_id=source_row.id,
                                 sort_order=len(linked)))
        if publish and row.status != "approved":
            row.status = "approved"
            row.published_at = row.published_at or now
            telegram_queued = telegram_channel.post_listing(db, row) is not None
        row.updated_at = now
    else:
        row = DownloadListing(
            slug=unique_slug(db, DownloadListing, clean["title"]),
            status="approved" if publish else "pending",
            published_at=now if publish else None,
            contributor_id=None,
            **{key: value for key, value in clean.items() if key not in ("tags_pending",)},
        )
        row.tags_pending = clean["tags_pending"]
        if game_id:
            row.game_listing_id = game_id
        db.add(row)
        db.flush()
        db.add(ListingSource(listing_id=row.id, source_id=source_row.id, sort_order=0))
        if publish:
            telegram_queued = telegram_channel.post_listing(db, row) is not None

    if record is None:
        record = ModImport(source=source, source_url=source_url, source_url_hash=key_hash,
                           source_id=str(_val(payload, "source_id", "") or "")[:64],
                           listing_id=row.id, game_listing_id=game_id, title=row.title,
                           author=author[:120],
                           likes=int(_val(payload, "likes", 0) or 0),
                           downloads_count=int(_val(payload, "downloads", 0) or 0),
                           action=action)
        db.add(record)
    else:
        record.listing_id = row.id
        record.game_listing_id = game_id
        record.title = row.title
        record.source_id = str(_val(payload, "source_id", "") or record.source_id or "")[:64]
        record.author = author[:120] or record.author
        record.likes = int(_val(payload, "likes", 0) or 0)
        record.downloads_count = int(_val(payload, "downloads", 0) or 0)
        record.action = action
        record.updated_at = now
    db.flush()

    patch_service.recount(db, row)
    recount_tags(db, previous_tags + list(row.tags or []) + list(row.tags_pending or []))
    if request is not None:
        try:
            audit(db, getattr(actor, "id", None), f"import.{kind}",
                  request, f"listing {row.id} via {source}")
        except Exception:
            pass
    db.commit()
    db.refresh(row)
    if action == "updated" and clean["images"] and previous_images:
        try:
            image_mirror.release_unused(db, previous_images)
        except Exception:
            pass
    return {
        "id": row.id,
        "slug": row.slug,
        "url": site_urls.listing_path(row),
        "action": action,
        "status": row.status,
        "game_listing_id": row.game_listing_id,
        "game_matched": game_row is not None,
        "translated": bool(translated),
        "warning": warning,
        "telegram_queued": bool(telegram_queued),
        "kind": row.kind,
        "tags": list(row.tags or []),
    }


def record_run(db, payload, actor):
    """Remember one pipeline batch so the admin dashboard can show its time and count."""
    from app.models import ImportRun

    run = ImportRun(
        source=str(_val(payload, "source", "gamebanana") or "gamebanana")[:32],
        actor_id=getattr(actor, "id", None),
        total=int(_val(payload, "total", 0) or 0),
        created=int(_val(payload, "created", 0) or 0),
        updated=int(_val(payload, "updated", 0) or 0),
        failed=int(_val(payload, "failed", 0) or 0),
        published=int(_val(payload, "published", 0) or 0),
        note=str(_val(payload, "note", "") or "")[:500],
        finished_at=datetime.now(timezone.utc),
    )
    started_raw = str(_val(payload, "started_at", "") or "").strip()
    if started_raw:
        try:
            run.started_at = datetime.fromisoformat(started_raw.replace("Z", "+00:00"))
        except ValueError:
            run.started_at = None
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"ok": True, "id": run.id, "total": run.total, "created": run.created,
            "updated": run.updated, "failed": run.failed,
            "ran_at": run.finished_at.isoformat() if run.finished_at else None}


def last_run_summary(db):
    """Newest GameBanana run for the dashboard, or a fallback from the newest import."""
    from datetime import timedelta
    from sqlalchemy import func
    from app.models import ImportRun, ModImport

    run = (db.query(ImportRun)
             .filter(ImportRun.source == "gamebanana")
             .order_by(ImportRun.finished_at.desc(), ImportRun.id.desc()).first())
    if run is not None:
        return {
            "ran_at": run.finished_at.isoformat() if run.finished_at else None,
            "total": int(run.total or 0),
            "created": int(run.created or 0),
            "updated": int(run.updated or 0),
            "failed": int(run.failed or 0),
            "published": int(run.published or 0),
            "source": run.source or "gamebanana",
        }
    newest = db.query(func.max(ModImport.updated_at)).filter(ModImport.source == "gamebanana").scalar()
    if not newest:
        return None
    if isinstance(newest, str):
        try:
            newest = datetime.fromisoformat(newest)
        except ValueError:
            return None
    if newest.tzinfo is None:
        newest = newest.replace(tzinfo=timezone.utc)
    window_start = newest - timedelta(hours=6)
    rows = (db.query(ModImport)
              .filter(ModImport.source == "gamebanana",
                      ModImport.updated_at >= window_start.replace(tzinfo=None))
              .all())
    created = sum(1 for item in rows if (item.action or "created") == "created")
    updated = sum(1 for item in rows if item.action == "updated")
    return {
        "ran_at": newest.isoformat(),
        "total": len(rows),
        "created": created,
        "updated": updated,
        "failed": 0,
        "published": 0,
        "source": "gamebanana",
    }
