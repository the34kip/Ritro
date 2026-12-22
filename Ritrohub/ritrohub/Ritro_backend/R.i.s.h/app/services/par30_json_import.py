"""Bulk JSON importer for Par30Games extraction files (release 111).

The extraction file is a JSON list (or an object with an ``items`` / ``results`` /
``games`` / ``records`` list) of game records in this shape::

    {
      "name": "...",
      "url": "https://par30games.net/.../download-.../",
      "description": "...",
      "minimum_requirements": {"os": "...", "processor": "...", ...},
      "recommended_requirements": {"os": "...", ...},
      "metadata": {"last_update": "...", "release_date": "...", "file_size": "...",
                   "source": "...", "rating": "5.0", "steam_appid": 123},
      "main_image": "https://...",
      "gallery_images": ["https://...", ...],
      "movies": ["https://....mp4", ...],
      "download_links": [{"version": "...", "urls": ["https://...", ...]}],
      "steam_appid": 123
    }

Only the pieces that can be mapped onto an existing draft ``DownloadListing`` are used:
title, description/body, requirements text, gallery images (external links, with
orientation tags in ``gallery_media``), movie links as gallery videos, download parts
from the ``download_links`` groups (each group's version becomes its label), the Steam
App ID, the cover (``main_image``; stored as WebP on the download server when that is
configured, otherwise kept as its external link), tags (when the record happens to carry
``genres`` / ``tags``) and the source site (Par30Games, Windows client). The listing is
always created as a pending draft (``status='pending'``).

The pure planning half (``normalize_record``, ``plan_records``) never touches the
database; the database runner (``run_import``) executes the planned creates/updates and
is shared by ``scripts/import_par30_json.py`` and
``POST /api/admin/auto-import/import-file``.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from app.services import gallery_media, steam_crawl
from app.services.downloads import (
    BODY_MAX,
    DESCRIPTION_MAX,
    DownloadValidationError,
    REQUIREMENTS_MAX,
    SUMMARY_MAX,
    TITLE_MAX,
    clean_text,
    clip_words,
    normalize_tags,
    strip_steam_suffix,
    validate_listing_payload,
    validate_part_url,
)
from app.services.link_check import is_video_link
from app.services import link_import
from app.services.link_import import clip

SITE_NAME = "Par30Games"
SITE_BASE = "https://par30games.net"
PAR30_HOSTS = {"par30games.net", "www.par30games.net"}
KIND = "game"
DRAFT_STATUS = "pending"

IMAGES_LIMIT = 6          # DownloadListing.images cap (normalize_images)
MEDIA_LIMIT = 12          # normalize_gallery_media cap
VIDEOS_LIMIT = 6
TAGS_LIMIT = 8            # normalize_tags cap
PARTS_LABEL_MAX = 60      # normalize_parts label cap
RECORDS_LIST_KEYS = ("items", "results", "games", "records", "data")

BODY_FALLBACK = "توضیحات این بازی از روی فایل ورودی خوانده نشد؛ متنش را در پنل کامل کن."
REQ_LABELS = (
    ("os", "سیستم عامل"),
    ("processor", "پردازنده"),
    ("cpu", "پردازنده"),
    ("memory", "حافظه"),
    ("ram", "حافظه"),
    ("graphics", "کارت گرافیک"),
    ("gpu", "کارت گرافیک"),
    ("directx", "DirectX"),
    ("network", "شبکه"),
    ("storage", "فضای ذخیره‌سازی"),
    ("sound", "صدا"),
    ("notes", "توضیح"),
)
_REQ_LABEL_MAP = dict(REQ_LABELS)
_REQ_ALIASES = {"cpu": "processor", "ram": "memory", "gpu": "graphics",
                "operating system": "os", "video card": "graphics",
                "hard drive": "storage", "disk": "storage"}
_REQ_ORDER = [key for key, _ in REQ_LABELS]
_TAG_SPLIT_RE = re.compile(r"[,،;/|]+")
_UNSET = object()


# --- input loading ---------------------------------------------------------------------

def records_from_data(data) -> list[dict]:
    """Accept the extraction JSON shape and return its list of record dicts."""
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        records = None
        for key in RECORDS_LIST_KEYS:
            value = data.get(key)
            if isinstance(value, list):
                records = value
                break
        if records is None:
            raise ValueError("فایل JSON باید یک فهرست از رکوردها باشد.")
    else:
        raise ValueError("فایل JSON باید یک فهرست از رکوردها باشد.")
    return [row for row in records if isinstance(row, dict)]


def load_records(path) -> list[dict]:
    """Read a JSON extraction file from disk (utf-8 / utf-8-sig) and parse its records."""
    file_path = Path(path)
    try:
        raw = file_path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ValueError("فایل JSON در این مسیر پیدا نشد.") from None
    except OSError as exc:
        raise ValueError(f"خواندن فایل ممکن نشد: {exc}") from None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON معتبر نیست: {exc.msg}") from None
    return records_from_data(data)


# --- field helpers ---------------------------------------------------------------------

def _as_appid(value) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _record_meta(record: dict) -> dict:
    meta = record.get("metadata")
    return meta if isinstance(meta, dict) else {}


def record_appid(record: dict) -> int | None:
    appid = _as_appid(record.get("steam_appid"))
    if appid is None:
        appid = _as_appid(_record_meta(record).get("steam_appid"))
    return appid


def _site_for(record: dict, url: str) -> tuple[str, str]:
    host = ""
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        host = ""
    if not host or host in PAR30_HOSTS or host.endswith(".par30games.net"):
        return SITE_NAME, SITE_BASE
    base = f"https://{host}"
    return host, base


_REQ_JUNK_VALUES = {"and operating system", "operating system", "and", "or newer",
                    "version", "bit", "required"}


def _clean_req_text(value) -> str:
    text = " ".join(str(value or "").replace("\u00a0", " ").split())
    text = re.sub(r"^[\s:\-–—|,;]+", "", text)
    text = re.sub(r"[\s;|,]+$", "", text).strip()
    if len(text) > 160:
        text = text[:160].rsplit(" ", 1)[0].strip()
    if len(text) < 2 or text.casefold() in _REQ_JUNK_VALUES:
        return ""
    return text


def requirements_text(value, *, max_length: int = REQUIREMENTS_MAX) -> str:
    """Turn a requirements object (or raw text) into unique readable labelled lines."""
    if value is None:
        return ""
    if isinstance(value, str):
        return clip(value.strip(), max_length)
    if isinstance(value, dict):
        lines: list[str] = []
        used: set[str] = set()
        seen_values: set[str] = set()
        for key in _REQ_ORDER:
            if key in value and key not in used:
                text = _clean_req_text(value.get(key))
                if text and text.casefold() not in seen_values:
                    lines.append(f"{_REQ_LABEL_MAP[key]}: {text}")
                    seen_values.add(text.casefold())
                used.add(key)
        for key, raw in value.items():
            if key in used:
                continue
            text = _clean_req_text(raw)
            if text and text.casefold() not in seen_values:
                label = _REQ_LABEL_MAP.get(str(key).lower(), str(key))
                lines.append(f"{label}: {text}")
                seen_values.add(text.casefold())
        return clip("\n".join(lines), max_length)
    if isinstance(value, list):
        lines: list[str] = []
        seen_values = set()
        for item in value:
            text = _clean_req_text(item)
            if text and text.casefold() not in seen_values:
                lines.append(text)
                seen_values.add(text.casefold())
        return clip("\n".join(lines), max_length)
    return clip(str(value).strip(), max_length)


def _record_requirement_fields(value) -> dict:
    """A requirements object/string from the JSON record as a canonical English dict."""
    if isinstance(value, dict):
        fields: dict[str, str] = {}
        for key, raw in value.items():
            text = _clean_req_text(raw)
            if not text:
                continue
            raw_key = str(key).strip().lower()
            name = _REQ_ALIASES.get(raw_key, raw_key)
            if name in _REQ_LABEL_MAP:
                fields[name] = text
        return fields
    if isinstance(value, str) and value.strip():
        return link_import.parse_requirements(value)
    return {}


def _merged_requirements(record: dict, description: str) -> tuple[str, str]:
    """Requirements from the record object, repaired and merged with description text."""
    min_text, rec_text = link_import.par30_requirement_sections(description or "")
    parsed_min = link_import.parse_requirements(min_text)
    parsed_rec = link_import.dedupe_requirement_fields(link_import.parse_requirements(rec_text),
                                                      previous=parsed_min)
    rec_min = _record_requirement_fields(record.get("minimum_requirements"))
    rec_rec = _record_requirement_fields(record.get("recommended_requirements"))
    min_fields: dict[str, str] = {}
    for source in (rec_min, parsed_min):
        for key, value in source.items():
            text = _clean_req_text(value)
            if text and key not in min_fields:
                min_fields[key] = text
    rec_fields: dict[str, str] = {}
    for source in (rec_rec, parsed_rec):
        for key, value in source.items():
            text = _clean_req_text(value)
            if not text or key in rec_fields:
                continue
            if text.casefold() in {v.casefold() for v in min_fields.values()}:
                continue
            rec_fields[key] = text

    def unique(fields: dict[str, str]) -> dict[str, str]:
        out: dict[str, str] = {}
        seen: set[str] = set()
        for key, value in fields.items():
            if value.casefold() in seen:
                continue
            seen.add(value.casefold())
            out[key] = value
        return out

    return requirements_text(unique(min_fields)), requirements_text(unique(rec_fields))

def _record_tags(record: dict, *, steam_lookup: dict | None = None) -> list[str]:
    """Tags from the record's genres/tags and, when given, the Steam genres."""
    meta = _record_meta(record)
    raw: list[str] = []
    sources = [record.get("tags"), record.get("genres"),
               meta.get("tags"), meta.get("genres")]
    if isinstance(steam_lookup, dict) and steam_lookup.get("genres"):
        if isinstance(steam_lookup.get("genres"), list):
            sources.extend(steam_lookup.get("genres") or [])
        else:
            sources.append(steam_lookup.get("genres"))
    for source in sources:
        if isinstance(source, str):
            raw.extend(part for part in _TAG_SPLIT_RE.split(source) if part.strip())
        elif isinstance(source, (list, tuple)):
            for item in source:
                if isinstance(item, dict):
                    item = item.get("name") or item.get("description") or ""
                text = str(item or "").strip()
                if text:
                    raw.append(text)
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        try:
            cleaned = normalize_tags([" ".join(str(item).split())])
        except DownloadValidationError:
            continue
        for tag in cleaned:
            key = tag.lower()
            if key not in seen:
                seen.add(key)
                out.append(tag)
        if len(out) >= TAGS_LIMIT:
            break
    return out[:TAGS_LIMIT]


def _image_urls(record: dict) -> list[str]:
    """Unique image URLs in order: main_image (cover) first, then gallery_images."""
    urls: list[str] = []
    keys: set[str] = set()

    def add(raw) -> None:
        if isinstance(raw, dict):
            raw = raw.get("url") or raw.get("src") or ""
        text = str(raw or "").strip()
        if not text:
            return
        key = text.split("?", 1)[0]
        if key in keys:
            return
        keys.add(key)
        urls.append(text)

    add(record.get("main_image"))
    gallery = record.get("gallery_images")
    if isinstance(gallery, str):
        gallery = [gallery]
    if isinstance(gallery, list):
        for item in gallery:
            add(item)
    return urls


def _cover_stored(appid: int | None, url: str):
    """Store the cover as WebP on the download server when remote storage is configured."""
    if not appid or not url:
        return None
    from app.services import gallery_media as media_service
    if not media_service.remote_store_ready():
        return None
    try:
        return media_service.store_artwork(int(appid), "header", url)
    except Exception:
        return None


def _build_gallery(record: dict, appid: int | None, store_artwork=_UNSET) -> tuple[list[str], list[dict], int]:
    """Images list + tagged gallery_media (images with orientation, movies as videos)."""
    images: list[str] = []
    media: list[dict] = []
    skipped = 0
    for index, url in enumerate(_image_urls(record)):
        if len(images) >= IMAGES_LIMIT or len(media) >= MEDIA_LIMIT:
            break
        entry = None
        if index == 0:
            stored = None
            if store_artwork is _UNSET:
                stored = _cover_stored(appid, url)
            elif callable(store_artwork):
                try:
                    stored = store_artwork(url)
                except Exception:
                    stored = None
            if isinstance(stored, dict) and str(stored.get("url") or "").startswith(("http://", "https://")):
                width = stored.get("width")
                height = stored.get("height")
                orientation = gallery_media.classify_orientation(width, height)
                entry = {
                    "url": str(stored["url"]),
                    "type": "image",
                    "orientation": orientation,
                    "width": int(width) if width else None,
                    "height": int(height) if height else None,
                    "name": "",
                    "thumbnail": "",
                }
        if entry is None:
            entry = gallery_media.image_entry(url)
        if entry is None:
            skipped += 1
            continue
        if any(existing.get("url") == entry["url"] for existing in media):
            continue
        images.append(entry["url"])
        media.append(entry)

    movies = record.get("movies")
    if isinstance(movies, (str, dict)):
        movies = [movies]
    if isinstance(movies, list):
        added_videos = 0
        for item in movies:
            if len(media) >= MEDIA_LIMIT or added_videos >= VIDEOS_LIMIT:
                break
            name = ""
            thumbnail = ""
            if isinstance(item, dict):
                url = str(item.get("url") or item.get("link") or item.get("src") or "").strip()
                name = str(item.get("name") or item.get("title") or "").strip()
                raw_thumb = str(item.get("thumbnail") or item.get("poster") or item.get("image") or "").strip()
                if raw_thumb.startswith(("http://", "https://")):
                    thumbnail = raw_thumb
            else:
                url = str(item or "").strip()
            if not url.startswith(("http://", "https://")):
                skipped += 1
                continue
            if any(existing.get("url") == url for existing in media):
                continue
            path = urlsplit(url).path.lower()
            video_kind = "webm" if path.endswith(".webm") else ("mp4" if path.endswith(".mp4") else "")
            media.append({
                "url": url,
                "type": "video",
                "orientation": "",
                "width": None,
                "height": None,
                "name": name[:120],
                "thumbnail": thumbnail,
                "video_kind": video_kind,
            })
            added_videos += 1
    return images[:IMAGES_LIMIT], media[:MEDIA_LIMIT], skipped


def _group_entries(group) -> list[tuple[str, str]]:
    """(hint, url) pairs of one download_links group."""
    if not isinstance(group, dict):
        return []
    urls = group.get("urls")
    if urls is None and group.get("url"):
        urls = [group]
    if isinstance(urls, (str, dict)):
        urls = [urls]
    if not isinstance(urls, list):
        return []
    entries: list[tuple[str, str]] = []
    for item in urls:
        hint = ""
        if isinstance(item, dict):
            url = str(item.get("url") or item.get("link") or "").strip()
            hint = str(item.get("label") or item.get("name") or item.get("quality") or "").strip()
        else:
            url = str(item or "").strip()
        if url:
            entries.append((hint, url))
    return entries


def _group_edition(group: dict) -> dict:
    """Edition details of one download_links group: version, crack, size, label."""
    raw_version = str(group.get("version") or group.get("label") or "").strip()
    entries = _group_entries(group)
    hints = " ".join(hint for hint, _url in entries if hint)
    urls = " ".join(url for _hint, url in entries)
    explicit_size = str(group.get("size") or "").strip()
    version = (link_import.detect_version(raw_version) or link_import.detect_version(hints)
               or link_import.detect_version(urls))
    crack = link_import.detect_crack(" ".join((raw_version, hints, urls)))
    size = (link_import.detect_size(explicit_size) or link_import.detect_size(raw_version)
            or link_import.detect_size(hints))
    label = link_import.edition_label(version, crack, size, fallback=raw_version)
    return {"version": version, "crack": crack, "size": size, "label": label}


def _describe_download_groups(record: dict) -> tuple[str, list[tuple[str, str]]]:
    """(edition label, [(hint, url)]) flattened from download_links groups."""
    version = ""
    entries: list[tuple[str, str]] = []
    groups = record.get("download_links")
    if isinstance(groups, dict):
        groups = [groups]
    if not isinstance(groups, list):
        return version, entries
    for group in groups:
        if not isinstance(group, dict):
            continue
        edition = _group_edition(group)
        group_version = edition["label"] or str(group.get("version") or "").strip()
        if group_version and not version:
            version = group_version[:40]
        entries.extend(_group_entries(group))
    if not version:
        version = str(record.get("version") or _record_meta(record).get("version") or "").strip()[:40]
    return version, entries


def download_links_to_parts(record: dict, *, page_url: str = "", site_name: str = SITE_NAME) -> tuple[list[dict], str, int]:
    """Download parts from download_links groups; falls back to the source page link.

    Each group becomes its own edition label (version + crack + size found in the
    group's version, link hints or filenames). Groups with the same version and crack
    are merged so their parts are numbered together. Returns ``(parts, source,
    skipped)`` where ``source`` is ``"download_links"`` when at least one link from the
    groups survived validation and ``"page"`` for the fallback.
    """
    raw_groups = record.get("download_links")
    if isinstance(raw_groups, dict):
        raw_groups = [raw_groups]
    if not isinstance(raw_groups, list):
        raw_groups = []
    editions: list[dict] = []
    by_key: dict[str, dict] = {}
    skipped = 0
    for group in raw_groups:
        if not isinstance(group, dict):
            continue
        edition = _group_edition(group)
        key = (f"{edition['version'].casefold()}|{edition['crack'].casefold()}"
               if (edition["version"] or edition["crack"]) else f"raw|{edition['label'].casefold()}")
        bucket = by_key.get(key)
        if bucket is None:
            bucket = {"label": edition["label"], "urls": []}
            by_key[key] = bucket
            editions.append(bucket)
        for hint, url in _group_entries(group):
            if is_video_link(url):
                skipped += 1
                continue
            try:
                clean_url = validate_part_url(url, field="download_parts")
            except DownloadValidationError:
                skipped += 1
                continue
            if any(existing == clean_url for _hint, existing in bucket["urls"]):
                continue
            bucket["urls"].append((hint, clean_url))
    parts: list[dict] = []
    entry_index = 0
    for edition in editions:
        label_base = edition["label"]
        total = len(edition["urls"])
        for local_index, (hint, clean_url) in enumerate(edition["urls"], 1):
            entry_index += 1
            if label_base:
                suffix = f" - پارت {local_index}" if total > 1 else ""
                if hint and hint not in label_base:
                    suffix = f"{suffix} - {hint}"
                room = max(1, PARTS_LABEL_MAX - len(suffix))
                label = f"{clip_words(label_base, room)}{suffix}"
            else:
                label = hint or f"پارت {entry_index}"
            label = clip_words(label, PARTS_LABEL_MAX) or f"پارت {entry_index}"
            label = clean_text(label, field="download_parts", min_length=1,
                               max_length=PARTS_LABEL_MAX)
            parts.append({"label": label, "url": clean_url})
    if parts:
        return parts, "download_links", skipped
    page = str(page_url or "").strip()
    if page:
        try:
            clean_page = validate_part_url(page, field="download_parts")
        except DownloadValidationError:
            return [], "page", skipped
        label = clean_text(clip_words(f"دانلود از {site_name}", PARTS_LABEL_MAX),
                           field="download_parts",
                           min_length=1, max_length=PARTS_LABEL_MAX)
        return [{"label": label, "url": clean_page}], "page", skipped
    return [], "page", skipped


# --- record normalization --------------------------------------------------------------

def _record_companies(record: dict, meta: dict, steam_lookup: dict | None = None) -> list[dict]:
    """Developer first, then publisher, from the record or a Steam lookup."""
    from app.services import companies as companies_service
    lookup: dict = {}
    if isinstance(steam_lookup, dict):
        lookup["developers"] = steam_lookup.get("developers") or []
        lookup["publishers"] = steam_lookup.get("publishers") or []
        for key in ("developer_logo", "publisher_logo", "developer_logos",
                    "publisher_logos", "company_logos", "logo_url", "header_image",
                    "capsule_imagev5", "capsule_image"):
            if steam_lookup.get(key):
                lookup[key] = steam_lookup[key]
    if not lookup.get("developers"):
        developers = record.get("developers") or record.get("developer") \
            or meta.get("developers") or meta.get("developer") or []
        if isinstance(developers, str):
            developers = [developers]
        lookup["developers"] = [str(item).strip() for item in developers if str(item).strip()]
    if not lookup.get("publishers"):
        publishers = record.get("publishers") or record.get("publisher") \
            or meta.get("publishers") or meta.get("publisher") or []
        if isinstance(publishers, str):
            publishers = [publishers]
        lookup["publishers"] = [str(item).strip() for item in publishers if str(item).strip()]
    if not lookup.get("developers") and not lookup.get("publishers"):
        return []
    entries = companies_service.steam_company_entries(lookup, limit=2)
    return [{"name": item["name"], "logo": item.get("logo") or ""} for item in entries]


def normalize_record(record: dict, *, store_artwork=_UNSET,
                     steam_lookup: dict | None = None) -> dict:
    """Map one extraction record onto a validated draft-listing payload.

    Returns ``{"ok": True, "payload": {...}, "meta": {...}, "error": ""}`` or
    ``{"ok": False, "payload": {}, "meta": {}, "error": "..."}``; never raises.
    """
    if not isinstance(record, dict):
        return {"ok": False, "payload": {}, "meta": {}, "error": "رکورد باید یک شیء باشد."}
    meta = _record_meta(record)
    name_raw = str(record.get("name") or record.get("title") or "").strip()
    if not name_raw:
        return {"ok": False, "payload": {}, "meta": {}, "error": "نام بازی خالی است."}
    # A name can arrive with a «(Steam 123)» marker or run past the 120-char title cap;
    # the App ID is stored separately, and the visible title is clamped at a word boundary.
    clean_name = strip_steam_suffix(name_raw)
    title = clean_text(clip_words(clean_name, TITLE_MAX), field="title",
                       max_length=TITLE_MAX)
    if len(title) < 3:
        title = clip_words(title + " بازی", TITLE_MAX)

    url_raw = str(record.get("url") or record.get("source_url") or "").strip()
    site_name, site_base = _site_for(record, url_raw)

    description_raw = str(record.get("description") or record.get("body") or "").strip()
    summary_source = description_raw.split("\n", 1)[0].strip() if description_raw else ""
    summary = clip(summary_source or f"{title} از {site_name}", SUMMARY_MAX)
    # The description keeps only the real game paragraphs (boilerplate, related-games
    # promo and the English blurb duplicate are stripped); notes the page carries in the
    # boilerplate (archive password, «راهنمای سریع») are kept separately.
    cleaned_description = link_import.clean_description_paragraphs(description_raw)
    description_text = cleaned_description or description_raw
    notes = link_import.par30_notes(description_raw)
    description = clip(description_text, DESCRIPTION_MAX)
    body = link_import.append_notes_footer(description_text, notes.get("notes") or "")
    body = clip(body, BODY_MAX)
    if len(body) < 20:
        body = (body + "\n\n" + BODY_FALLBACK).strip() if body else BODY_FALLBACK
    body = clip(body, BODY_MAX)

    appid = record_appid(record)
    images, media, skipped_media = _build_gallery(record, appid, store_artwork=store_artwork)

    req_min, req_rec = _merged_requirements(record, description_raw)
    has_requirements = bool(req_min or req_rec)

    parts, parts_source, skipped_parts = download_links_to_parts(
        record, page_url=url_raw, site_name=site_name)
    version, _ = _describe_download_groups(record)
    if not version:
        version = (link_import.detect_version(cleaned_description or description_raw)
                   or str(record.get("version") or meta.get("version") or "").strip())[:40]

    file_size = str(record.get("file_size") or meta.get("file_size") or "").strip()[:40]
    tags = _record_tags(record, steam_lookup=steam_lookup)
    company_payload = _record_companies(record, meta, steam_lookup=steam_lookup)
    is_no_steam = str(record.get("status") or "").strip().lower() == "no_steam"

    raw = {
        "title": title,
        "kind": KIND,
        "summary": summary,
        "description": description,
        "body": body,
        "source_site_name": site_name[:120],
        "source_site_url": url_raw,
        "source_site_logo": "",
        "images": images,
        "gallery_media": media,
        "requirements_min": req_min,
        "requirements_recommended": req_rec,
        "companies": company_payload,
        "download_parts": parts,
        "archive_password": str(notes.get("password") or "")[:120],
        "tags": tags,
        "contributor_name": "",
        "file_size_label": file_size,
        "file_format": "",
        "version": version[:40],
        "video_url": "",
    }
    try:
        clean = validate_listing_payload(raw, require_parts=False)
    except DownloadValidationError as exc:
        return {"ok": False, "payload": {}, "meta": {}, "error": exc.message}
    clean["steam_appid"] = appid
    clean_meta = {
        "steam_appid": appid,
        "status": str(record.get("status") or "").strip() or ("no_steam" if is_no_steam else "ok"),
        "site_name": site_name,
        "site_base": site_base,
        "source_url": clean.get("source_site_url") or "",
        "has_description": bool(description_raw),
        "has_requirements": has_requirements,
        "has_password": bool(notes.get("password")),
        "has_gallery": bool(images),
        "parts_source": parts_source,
        "image_count": len(images),
        "video_count": sum(1 for item in clean.get("gallery_media") or [] if item.get("type") == "video"),
        "part_count": len(clean.get("download_parts") or []),
        "skipped_media": skipped_media,
        "skipped_part_urls": skipped_parts,
        "rating": str(meta.get("rating") or "").strip(),
        "last_update": str(meta.get("last_update") or "").strip(),
        "release_date": str(meta.get("release_date") or "").strip(),
    }
    return {"ok": True, "payload": clean, "meta": clean_meta, "error": ""}


# --- duplicate index + planning (pure) -------------------------------------------------

def index_existing(rows) -> dict:
    """Build the duplicate index and id lookups from ``{id, steam_appid, title, urls}`` rows."""
    index_rows: list[dict] = []
    by_appid: dict[int, int] = {}
    by_url: dict[str, int] = {}
    by_title: dict[str, int] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        appid = _as_appid(row.get("steam_appid"))
        title = str(row.get("title") or "")
        urls: list[str] = []
        for raw in (row.get("urls") or []):
            text = str(raw or "").strip()
            if text:
                urls.append(text)
        if row.get("source_site_url"):
            text = str(row.get("source_site_url") or "").strip()
            if text:
                urls.append(text)
        index_rows.append({"steam_appid": appid, "title": title, "urls": urls})
        row_id = row.get("id")
        if row_id is None:
            continue
        if appid:
            by_appid.setdefault(appid, row_id)
        for url in urls:
            norm = steam_crawl.normalize_site_url(url)
            if norm:
                by_url.setdefault(norm, row_id)
        for key in steam_crawl._title_keys(title):  # noqa: SLF001 - same keys duplicate_reason uses
            by_title.setdefault(key, row_id)
    return {
        "index": steam_crawl.build_dedupe_index(index_rows),
        "by_appid": by_appid,
        "by_url": by_url,
        "by_title": by_title,
    }


def _lookup_existing_id(state: dict, *, reason: str, appid, title: str, url: str):
    if reason == "appid" and appid:
        found = state["by_appid"].get(int(appid))
        if found is not None:
            return found
    if reason == "title":
        for key in steam_crawl._title_keys(title):  # noqa: SLF001
            if key in state["by_title"]:
                return state["by_title"][key]
    if reason == "url" and url:
        norm = steam_crawl.normalize_site_url(url)
        if norm and norm in state["by_url"]:
            return state["by_url"][norm]
    # Fall back to any identity that matches when the reason pointed elsewhere.
    if appid:
        found = state["by_appid"].get(int(appid))
        if found is not None:
            return found
    for key in steam_crawl._title_keys(title):  # noqa: SLF001
        if key in state["by_title"]:
            return state["by_title"][key]
    if url:
        norm = steam_crawl.normalize_site_url(url)
        if norm and norm in state["by_url"]:
            return state["by_url"][norm]
    return None


def _note_new_in_state(state: dict, *, appid, title: str, url: str) -> None:
    steam_crawl.add_to_dedupe_index(
        state["index"],
        appid=appid or 0,
        title=title or "",
        urls=[url] if url else [],
    )
    # Existing-id maps stay untouched: a planned row in this batch has no listing id yet,
    # so a repeated record in the same batch is skipped rather than "updated".


def plan_records(records, existing_rows=(), *, limit: int | None = None, update: bool = False,
                 store_artwork=_UNSET, steam_lookup_fn=None) -> dict:
    """Pure plan: normalize every record, detect duplicates and decide create/update/skip.

    ``steam_lookup_fn(appid) -> dict`` is optional: when given, a record with a Steam App
    ID and no genres/companies of its own takes its tags from Steam's genres and its
    company from Steam's developer/publisher list.
    """
    records_list = list(records or [])
    if limit is not None:
        try:
            cap = int(limit)
        except (TypeError, ValueError):
            cap = 0
        if cap > 0:
            records_list = records_list[:cap]

    state = index_existing(existing_rows)
    summary = {
        "total": len(records_list),
        "processed": 0,
        "created": 0,
        "updated": 0,
        "skipped": 0,
        "failed": 0,
        "skipped_reasons": {},
        "errors": [],
        "items": [],
        "dry_run": False,
        "update": bool(update),
    }
    actions: list[dict] = []

    for position, record in enumerate(records_list, start=1):
        summary["processed"] = position
        lookup = None
        appid_for_lookup = record_appid(record) if isinstance(record, dict) else None
        if (steam_lookup_fn is not None and appid_for_lookup
                and not any(record.get(key) for key in ("genres", "tags", "developers", "publishers"))):
            try:
                lookup = steam_lookup_fn(appid_for_lookup)
            except Exception:
                lookup = None
            if not isinstance(lookup, dict) or lookup.get("ok") is False:
                lookup = None
        result = normalize_record(record, store_artwork=store_artwork, steam_lookup=lookup)
        if not result.get("ok"):
            summary["failed"] += 1
            if len(summary["errors"]) < 30:
                name = str((record or {}).get("name") or f"رکورد {position}") if isinstance(record, dict) else f"رکورد {position}"
                summary["errors"].append(f"{name}: {result.get('error') or 'رکورد نامعتبر'}")
            continue
        payload = result["payload"]
        meta = result["meta"]
        appid = payload.get("steam_appid") or 0
        title = payload.get("title") or ""
        url = payload.get("source_site_url") or ""
        reason = steam_crawl.duplicate_reason(
            state["index"], appid=appid, title=title, url=url)
        if reason:
            listing_id = _lookup_existing_id(
                state, reason=reason, appid=appid, title=title, url=url)
            if update and listing_id is not None:
                summary["updated"] += 1
                summary["items"].append({
                    "action": "updated",
                    "listing_id": listing_id,
                    "title": title,
                    "appid": appid or None,
                    "url": url,
                })
                actions.append({
                    "action": "update",
                    "listing_id": listing_id,
                    "payload": payload,
                    "meta": meta,
                })
            else:
                summary["skipped"] += 1
                key = reason if listing_id is not None or reason in ("appid", "title", "url") else "duplicate"
                if update and listing_id is None:
                    key = "duplicate_in_batch"
                summary["skipped_reasons"][key] = summary["skipped_reasons"].get(key, 0) + 1
            continue

        summary["created"] += 1
        summary["items"].append({
            "action": "created",
            "listing_id": None,
            "title": title,
            "appid": appid or None,
            "url": url,
        })
        actions.append({
            "action": "create",
            "listing_id": None,
            "payload": payload,
            "meta": meta,
        })
        _note_new_in_state(state, appid=appid, title=title, url=url)

    return {"summary": summary, "actions": actions}


# --- database runner -------------------------------------------------------------------

def load_existing_rows(db) -> list[dict]:
    """Read every listing (any status, drafts included) for the duplicate index."""
    from app.models import DownloadListing
    rows: list[dict] = []
    query = db.query(
        DownloadListing.id, DownloadListing.steam_appid, DownloadListing.title,
        DownloadListing.source_site_url, DownloadListing.download_parts)
    for row_id, appid, title, source_url, parts in query.all():
        urls: list[str] = []
        if source_url:
            urls.append(str(source_url))
        for part in parts or []:
            if isinstance(part, dict):
                part_url = str(part.get("url") or "").strip()
                if part_url:
                    urls.append(part_url)
        rows.append({
            "id": row_id,
            "steam_appid": appid,
            "title": title or "",
            "urls": urls,
        })
    return rows


def apply_update(row, payload: dict, meta: dict) -> None:
    """Apply an --update refresh onto an existing listing without wiping known fields."""
    if meta.get("has_description"):
        row.summary = payload["summary"]
        row.description = payload["description"]
        row.body = payload["body"]
    if meta.get("has_requirements"):
        row.requirements_min = payload["requirements_min"]
        row.requirements_recommended = payload["requirements_recommended"]
    if meta.get("has_gallery") and payload.get("images"):
        row.images = payload["images"]
        row.gallery_media = payload["gallery_media"]
    if meta.get("parts_source") == "download_links" and payload.get("download_parts"):
        row.download_parts = payload["download_parts"]
    if payload.get("file_size_label"):
        row.file_size_label = payload["file_size_label"]
    if payload.get("version"):
        row.version = payload["version"]
    if payload.get("steam_appid") and not getattr(row, "steam_appid", None):
        row.steam_appid = payload["steam_appid"]
    if payload.get("tags") and not (getattr(row, "tags", None) or []):
        row.tags = payload["tags"]
    if meta.get("has_password") and payload.get("archive_password"):
        row.archive_password = payload["archive_password"]


def _windows_client(db):
    from app.models import SourceSite
    try:
        return (db.query(SourceSite)
                  .filter(SourceSite.kind == "client", SourceSite.name.ilike("windows"))
                  .order_by(SourceSite.id.asc()).first())
    except Exception:
        return None


def _steam_lookup(appid):
    from app.services import steam_import
    return steam_import.lookup(int(appid))


def run_import(db, actor, records, *, dry_run: bool = False, update: bool = False,
               limit: int | None = None, store_artwork=_UNSET, steam_lookup_fn=None) -> dict:
    """Import records into draft listings; returns the summary counts dictionary.

    Live runs enrich records with Steam genres and the developer company through a Steam
    lookup (``steam_lookup_fn`` overrides it); a dry run stays offline.
    """
    existing_rows = load_existing_rows(db)
    lookup_fn = steam_lookup_fn if steam_lookup_fn is not None else (
        None if dry_run else _steam_lookup)
    plan = plan_records(records, existing_rows, limit=limit, update=update,
                        store_artwork=store_artwork, steam_lookup_fn=lookup_fn)
    summary = plan["summary"]
    summary["dry_run"] = bool(dry_run)
    if dry_run:
        return summary

    from app.api import downloads as downloads_api
    from app.models import DownloadListing
    from app.services import sources as sources_service

    for action in plan["actions"]:
        payload = action["payload"]
        meta = action["meta"]
        if action["action"] == "update":
            try:
                row = db.get(DownloadListing, int(action["listing_id"]))
                if row is None:
                    summary["updated"] -= 1
                    summary["failed"] += 1
                    if len(summary["errors"]) < 30:
                        summary["errors"].append(f"{payload.get('title')}: ردیف برای به‌روزرسانی پیدا نشد.")
                    continue
                apply_update(row, payload, meta)
                db.commit()
            except Exception as exc:  # noqa: BLE001 - one bad record never stops the batch
                try:
                    db.rollback()
                except Exception:
                    pass
                summary["updated"] -= 1
                summary["failed"] += 1
                if len(summary["errors"]) < 30:
                    summary["errors"].append(
                        f"{payload.get('title')}: {getattr(exc, 'message', '') or exc or type(exc).__name__}")
            continue

        # create a draft
        if actor is None:
            summary["created"] -= 1
            summary["failed"] += 1
            if len(summary["errors"]) < 30:
                summary["errors"].append("حساب مدیر برای ثبت پیش‌نویس‌ها پیدا نشد.")
            continue
        try:
            clean = dict(payload)
            source_row = None
            if clean.get("source_site_name"):
                source_row = sources_service.resolve_or_create_source(
                    db, clean["source_site_name"], meta.get("site_base") or SITE_BASE)
            client_row = _windows_client(db)
            row = downloads_api._create_listing(
                db, None, actor, clean, status=DRAFT_STATUS,
                sources=[source_row] if source_row is not None else [],
                clients=[client_row] if client_row is not None else [],
            )
            for item in reversed(summary["items"]):
                if item.get("action") == "created" and item.get("listing_id") is None \
                        and item.get("title") == clean.get("title") \
                        and item.get("url") == meta.get("source_url"):
                    item["listing_id"] = row.id
                    item["slug"] = row.slug
                    break
        except Exception as exc:  # noqa: BLE001 - one bad record never stops the batch
            try:
                db.rollback()
            except Exception:
                pass
            summary["created"] -= 1
            summary["failed"] += 1
            for item in summary["items"]:
                if item.get("action") == "created" and item.get("listing_id") is None \
                        and item.get("title") == payload.get("title") \
                        and item.get("url") == meta.get("source_url"):
                    item["action"] = "failed"
                    break
            if len(summary["errors"]) < 30:
                summary["errors"].append(
                    f"{payload.get('title')}: {getattr(exc, 'message', '') or exc or type(exc).__name__}")
    return summary


__all__ = [
    "BODY_FALLBACK", "DRAFT_STATUS", "KIND", "SITE_BASE", "SITE_NAME",
    "apply_update", "download_links_to_parts", "index_existing", "load_existing_rows",
    "load_records", "normalize_record", "plan_records", "record_appid",
    "records_from_data", "requirements_text", "run_import",
]
