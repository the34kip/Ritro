"""Validation for the public downloads directory.

A listing is a page of its own: source site with its logo, kind, gallery, long body,
minimum and recommended requirements, up to three companies, numbered download parts,
an optional archive password and tags. Ritro does not mirror the files and never
fetches them at submission time, so what we enforce here is the shape of every link
and every text field, plus a review step before publication.

Everything in this module is pure Python so it can be unit-tested without a database.
"""
from __future__ import annotations

import ipaddress
import re
import secrets
import unicodedata
from typing import Any
from urllib.parse import urlsplit

from app.services.video import VideoLinkError, resolve_video
from app.services import download_gate

ALLOWED_SCHEMES = {"http", "https"}
BANNED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".home.arpa")
BANNED_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost", "metadata.google.internal"}
BANNED_PATH_EXTENSIONS = {".exe", ".scr", ".bat", ".cmd", ".msi", ".com", ".pif", ".jar"}
MAX_URL_LENGTH = 1024

KINDS = ("mod", "game", "localization", "featured", "tool")
KIND_LABELS_FA = {"mod": "مود", "game": "بازی", "localization": "فارسی‌ساز", "featured": "پیشنهادی",
                  "tool": "ابزار"}

TITLE_MIN, TITLE_MAX = 3, 120
SUMMARY_MAX = 240
DESCRIPTION_MAX = 600
BODY_MIN, BODY_MAX = 20, 20000
REQUIREMENTS_MAX = 2000
SOURCE_SITE_MIN, SOURCE_SITE_MAX = 2, 120
CONTRIBUTOR_MAX = 80
SIZE_LABEL_MAX = 40
FORMAT_MAX = 16
PASSWORD_MAX = 120
MAX_IMAGES = 6
MAX_COMPANIES = 2
# Release 50: no part-count cap; some games ship 60+ parts, so the list length is
# bounded only by the request body limit, never by a number here.
MAX_TAGS = 8
TAG_MAX = 30
MAX_PINNED = 6
VERSION_MAX = 40

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HTML_TAG = re.compile(r"<[^>]{0,200}>")
_SLUG_STRIP = re.compile(r"[^a-z0-9\u0600-\u06FF]+")
_TAG_ALLOWED = re.compile(r"^[\w\u0600-\u06FF#+\-.\u200c ]{1,30}$", re.UNICODE)

SUSPICIOUS_HINTS = ("shorturl", "bit.ly", "tinyurl", "cutt.ly", "t.co/", "goo.gl", "adf.ly", "shorte.st")


class DownloadValidationError(ValueError):
    """Raised with a message that is safe to show to the contributor."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


_STEAM_SUFFIX_RE = re.compile(r"\s*\(\s*Steam\s+\d+\s*\)\s*$", re.IGNORECASE)


def strip_steam_suffix(value: Any) -> str:
    """Drop a trailing «(Steam 123456)» marker from a generated title; the App ID is
    stored in its own column, so the visible title should carry the game's real name."""
    text = " ".join(str(value or "").split())
    return _STEAM_SUFFIX_RE.sub("", text).strip()


def clip_words(value: Any, max_length: int) -> str:
    """Trim text to at most max_length characters, preferring a word boundary."""
    text = " ".join(str(value or "").split())
    limit = max(1, int(max_length))
    if len(text) <= limit:
        return text
    cut = text[:limit]
    index = cut.rfind(" ")
    if index >= max(1, limit // 2):
        cut = cut[:index]
    cut = cut.rstrip(" -–—.,:;/")
    return cut or text[:limit].strip()


def clean_text(value: Any, *, field: str, min_length: int = 0, max_length: int = 1000, multiline: bool = False) -> str:
    text = unicodedata.normalize("NFC", str(value or ""))
    text = _CONTROL_CHARS.sub(" ", text)
    if multiline:
        text = re.sub(r"\r\n?", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = "\n".join(line.strip() for line in text.split("\n")).strip()
    else:
        text = re.sub(r"\s+", " ", text).strip()
    if _HTML_TAG.search(text):
        raise DownloadValidationError(field, "متن نباید شامل تگ HTML باشد.")
    if len(text) < min_length:
        raise DownloadValidationError(field, f"این فیلد باید حداقل {min_length} کاراکتر باشد.")
    if len(text) > max_length:
        raise DownloadValidationError(field, f"این فیلد نباید بیشتر از {max_length} کاراکتر باشد.")
    return text


def validate_url(raw: Any, *, field: str = "download_url", allow_path_file: bool = True, allow_home: bool = False) -> str:
    """Return a normalized http(s) URL or raise DownloadValidationError."""
    text = str(raw or "").strip()
    if not text:
        raise DownloadValidationError(field, "لینک را وارد کن.")
    if len(text) > MAX_URL_LENGTH:
        raise DownloadValidationError(field, f"لینک نباید بیشتر از {MAX_URL_LENGTH} کاراکتر باشد.")
    if any(ch.isspace() for ch in text):
        raise DownloadValidationError(field, "لینک نباید فاصله داشته باشد.")
    # A link typed without a scheme (a host/path with a dot, like «example.com/file.zip»)
    # is read as https. Anything that names another scheme on purpose — javascript:, data:,
    # ftp:, file: — keeps its scheme and is refused by the check below.
    if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text) and not text.startswith("//"):
        head = text.split("/", 1)[0]
        if "." in head and not head.startswith("."):
            text = "https://" + text
    try:
        parts = urlsplit(text)
    except ValueError:
        raise DownloadValidationError(field, "ساختار لینک معتبر نیست.") from None

    scheme = (parts.scheme or "").lower()
    if scheme not in ALLOWED_SCHEMES:
        raise DownloadValidationError(field, "فقط لینک‌های http یا https پذیرفته می‌شوند.")
    if parts.username or parts.password:
        raise DownloadValidationError(field, "لینک نباید نام کاربری یا رمز داشته باشد.")

    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise DownloadValidationError(field, "لینک باید نام دامنه داشته باشد.")
    if host in BANNED_HOSTS or host.endswith(BANNED_HOST_SUFFIXES):
        raise DownloadValidationError(field, "لینک باید به یک سایت عمومی اشاره کند.")
    if "." not in host:
        raise DownloadValidationError(field, "نام دامنه کامل نیست.")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise DownloadValidationError(field, "لینک‌های شبکهٔ داخلی پذیرفته نمی‌شوند.")

    try:
        port = parts.port
    except ValueError:
        raise DownloadValidationError(field, "پورت لینک معتبر نیست.") from None
    if port not in (None, 80, 443):
        raise DownloadValidationError(field, "لینک باید روی پورت استاندارد ۸۰ یا ۴۴۳ باشد.")

    if parts.path in {"", "/"} and not parts.query and not allow_home:
        raise DownloadValidationError(field, "لینک باید به صفحهٔ فایل یا دانلود اشاره کند، نه فقط به صفحهٔ اصلی سایت.")

    if allow_path_file:
        lowered = parts.path.lower()
        for ext in BANNED_PATH_EXTENSIONS:
            if lowered.endswith(ext):
                raise DownloadValidationError(
                    field, "لینک مستقیم فایل اجرایی ویندوز پذیرفته نمی‌شود؛ صفحهٔ رسمی دانلود را بفرست.")

    rebuilt = f"{scheme}://{parts.netloc}{parts.path}"
    if parts.query:
        rebuilt = f"{rebuilt}?{parts.query}"
    return rebuilt


def validate_image_ref(raw: Any, *, field: str) -> str:
    """Gallery and logo images: an /assets or /data path of this site, or an http(s) URL.

    A pasted URL is stored as it is given (only the scheme/host is checked), so an image
    hosted anywhere sensible works without re-uploading it.
    """
    text = str(raw or "").strip()
    if not text:
        raise DownloadValidationError(field, "آدرس تصویر خالی است.")
    from app.services.link_check import is_video_link
    if is_video_link(text):
        raise DownloadValidationError(field, "لینک ویدیو ذخیره نمی‌شود؛ فقط تصویر بفرست.")
    for prefix in ("/assets/", "/data/"):
        if text.startswith(prefix) and ".." not in text and len(text) <= MAX_URL_LENGTH:
            return text
    return validate_url(text, field=field, allow_path_file=False)


def validate_part_url(raw: Any, *, field: str = "download_parts") -> str:
    """A download part link: a site-hosted path under /data/downloads/ or an http(s) URL.

    A hosted file (one the site streams or mirrors) is stored as the canonical
    ``/data/downloads/<name>`` path; the public API never hands that path out, it only
    issues a short-lived signed token. External source-site links are validated exactly as
    before and stay direct links.
    """
    text = str(raw or "").strip()
    if text and download_gate.is_hosted(text):
        return download_gate.canonical_part_url(text)
    return validate_url(text, field=field)


def validate_site_url(raw: Any, *, field: str = "url") -> str:
    """A site's own address: http(s), public host, standard port, root page allowed."""
    text = str(raw or "").strip()
    if not text:
        raise DownloadValidationError(field, "آدرس سایت را وارد کن.")
    if len(text) > MAX_URL_LENGTH:
        raise DownloadValidationError(field, f"آدرس سایت نباید بیشتر از {MAX_URL_LENGTH} کاراکتر باشد.")
    if any(ch.isspace() for ch in text):
        raise DownloadValidationError(field, "آدرس سایت نباید فاصله داشته باشد.")
    try:
        parts = urlsplit(text)
    except ValueError:
        raise DownloadValidationError(field, "ساختار آدرس معتبر نیست.") from None
    scheme = (parts.scheme or "").lower()
    if scheme not in ALLOWED_SCHEMES:
        raise DownloadValidationError(field, "فقط آدرس‌های http یا https پذیرفته می‌شوند.")
    if parts.username or parts.password:
        raise DownloadValidationError(field, "آدرس سایت نباید نام کاربری یا رمز داشته باشد.")
    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host or "." not in host:
        raise DownloadValidationError(field, "نام دامنه کامل نیست.")
    if host in BANNED_HOSTS or host.endswith(BANNED_HOST_SUFFIXES):
        raise DownloadValidationError(field, "آدرس باید به یک سایت عمومی اشاره کند.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise DownloadValidationError(field, "آدرس‌های شبکهٔ داخلی پذیرفته نمی‌شوند.")
    try:
        port = parts.port
    except ValueError:
        raise DownloadValidationError(field, "پورت آدرس معتبر نیست.") from None
    if port not in (None, 80, 443):
        raise DownloadValidationError(field, "آدرس باید روی پورت استاندارد ۸۰ یا ۴۴۳ باشد.")
    rebuilt = f"{scheme}://{parts.netloc}{parts.path}"
    if parts.query:
        rebuilt = f"{rebuilt}?{parts.query}"
    return rebuilt.rstrip("/")


def is_suspicious_host(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(hint in host or hint in url.lower() for hint in SUSPICIOUS_HINTS)


def slugify(title: str, *, fallback: str = "download") -> str:
    text = unicodedata.normalize("NFKC", str(title or "")).lower().strip()
    text = _SLUG_STRIP.sub("-", text).strip("-")
    text = re.sub(r"-{2,}", "-", text)
    if not text:
        text = f"{fallback}-{secrets.token_hex(3)}"
    return text[:120]


def unique_slug(db, model, title: str) -> str:
    base = slugify(title)
    candidate = base
    for _ in range(6):
        exists = db.query(model.id).filter(model.slug == candidate).first()
        if not exists:
            return candidate
        candidate = f"{base[:110]}-{secrets.token_hex(3)}"
    return f"{base[:100]}-{secrets.token_hex(6)}"


KIND_ALIASES = {"مود": "mod", "بازی": "game", "فارسی‌ساز": "localization",
                "فارسیساز": "localization", "پیشنهادی": "featured",
                "localisation": "localization", "ابزار": "tool", "ابزارها": "tool",
                "برنامه": "tool", "tools": "tool"}


def normalize_kind(raw: Any) -> str:
    kind = str(raw or "mod").strip().lower()
    kind = KIND_ALIASES.get(kind, kind)
    if kind not in KINDS:
        raise DownloadValidationError("kind", "نوع آیتم باید مود، بازی، فارسی‌ساز یا پیشنهادی باشد.")
    return kind


def kind_filter(raw: Any) -> str:
    """The canonical kind token for a query filter, or '' when it must be ignored."""
    kind = str(raw or "").strip().lower()
    kind = KIND_ALIASES.get(kind, kind)
    return kind if kind in KIND_LABELS_FA else ""


def normalize_tags(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [part for part in re.split(r"[,\n]", raw)]
    if not isinstance(raw, list):
        raise DownloadValidationError("tags", "برچسب‌ها باید فهرست باشند.")
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        tag = re.sub(r"\s+", " ", str(item or "")).strip()
        if not tag:
            continue
        if not _TAG_ALLOWED.match(tag):
            raise DownloadValidationError("tags", f"برچسب «{tag[:20]}» مجاز نیست؛ حداکثر ۳۰ کاراکتر و بدون کاراکتر خاص.")
        if tag.lower() in seen:
            continue
        seen.add(tag.lower())
        out.append(tag)
    if len(out) > MAX_TAGS:
        raise DownloadValidationError("tags", f"حداکثر {MAX_TAGS} برچسب مجاز است.")
    return out


def normalize_images(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [line for line in raw.splitlines()]
    if not isinstance(raw, list):
        raise DownloadValidationError("images", "گالری باید فهرست آدرس تصویر باشد.")
    out = [validate_image_ref(item, field="images") for item in raw if str(item or "").strip()]
    if len(out) > MAX_IMAGES:
        raise DownloadValidationError("images", f"حداکثر {MAX_IMAGES} تصویر مجاز است.")
    return out


def normalize_gallery_media(raw: Any) -> list[dict]:
    """Tagged gallery media: images with orientation and external video (trailer) links.

    Each item is a dict with a validated URL and ``type`` (image|video); images may carry
    an orientation (square|portrait|landscape) and measured width/height, videos a name,
    a thumbnail and the file kind (mp4|webm). The URLs are the same public http(s)
    addresses a gallery image already accepts; nothing is fetched here.
    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise DownloadValidationError("gallery_media", "گالری رسانه باید فهرست باشد.")
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        url_raw = str(item.get("url") or "").strip()
        if not url_raw:
            continue
        kind = str(item.get("type") or "image").strip().lower()
        if kind not in ("image", "video"):
            kind = "image"
        try:
            if kind == "video":
                url = validate_url(url_raw, field="gallery_media", allow_path_file=False)
            else:
                url = validate_image_ref(url_raw, field="gallery_media")
        except DownloadValidationError:
            # Release 108: one bad entry never breaks saving the listing; skip it.
            continue
        if url in seen:
            continue
        seen.add(url)
        orientation = str(item.get("orientation") or "").strip().lower()
        if orientation not in ("square", "portrait", "landscape"):
            orientation = ""
        width = item.get("width")
        height = item.get("height")
        try:
            width = int(width) if width else None
            height = int(height) if height else None
        except (TypeError, ValueError):
            width = height = None
        if width is not None and not (0 < width <= 100000):
            width = None
        if height is not None and not (0 < height <= 100000):
            height = None
        thumbnail_raw = str(item.get("thumbnail") or "").strip()
        thumbnail = ""
        if thumbnail_raw:
            try:
                thumbnail = validate_image_ref(thumbnail_raw, field="gallery_media")
            except DownloadValidationError:
                thumbnail = ""
        video_kind = str(item.get("video_kind") or "").strip().lower()
        if video_kind not in ("mp4", "webm"):
            video_kind = ""
        out.append({
            "url": url,
            "type": kind,
            "orientation": orientation,
            "width": width,
            "height": height,
            "name": str(item.get("name") or "").strip()[:120],
            "thumbnail": thumbnail,
            "video_kind": video_kind,
        })
        if len(out) >= 12:
            break
    return out


def normalize_companies(raw: Any) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise DownloadValidationError("companies", "شرکت‌ها باید فهرست باشند.")
    if len(raw) > MAX_COMPANIES:
        raise DownloadValidationError("companies", f"حداکثر {MAX_COMPANIES} شرکت یا سازنده مجاز است.")
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("name"), field="companies", max_length=80)
        if not name:
            continue
        logo = str(item.get("logo") or "").strip()
        out.append({"name": name, "logo": validate_image_ref(logo, field="companies") if logo else ""})
    return out


def normalize_parts(raw: Any, *, required: bool = True) -> list[dict]:
    if raw is None:
        raw = []
    if isinstance(raw, str):
        raw = [line for line in raw.splitlines() if line.strip()]
    if not isinstance(raw, list):
        raise DownloadValidationError("download_parts", "لینک‌های دانلود باید فهرست باشند.")
    out = []
    for item in raw:
        if isinstance(item, str):
            item = {"url": item}
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        from app.services.link_check import is_video_link
        if is_video_link(url):
            raise DownloadValidationError("download_parts",
                                          "لینک ویدیو برای بخش دانلود ذخیره نمی‌شود؛ لینک فایل بده.")
        # The default label follows the kept parts, not the input position, so an empty
        # row in the middle never leaves a listing starting at «پارت ۲».
        number = len(out) + 1
        raw_label = str(item.get("label") or "").strip()
        if not raw_label:
            raw_label = f"پارت {number}"
        # Release 111 fix: importers generate labels from site versions that can run past
        # 60 chars; clamp at a word boundary instead of refusing the whole record.
        raw_label = clip_words(raw_label, 60) or f"پارت {number}"
        label = clean_text(raw_label, field="download_parts", min_length=1, max_length=60)
        part = {"label": label, "url": validate_part_url(url, field="download_parts")}
        # Release 118: the part's own size («2 GB», «806 MB») stays a separate field,
        # never mixed into the label; empty keeps the old two-field shape.
        size_raw = item.get("size", item.get("size_label", ""))
        if size_raw not in (None, ""):
            try:
                size_text = clean_text(str(size_raw), field="download_parts", max_length=24)
            except DownloadValidationError:
                size_text = ""
            if size_text:
                part["size"] = size_text
        # Group tag for the download list: the crack/edition name (FitGirl, ElAmigos, DODI, RUNE)
        # so the page draws one section per crack with its own parts.
        crack_raw = str(item.get("crack") or item.get("edition") or item.get("group") or "").strip()
        if crack_raw:
            try:
                crack_text = clean_text(crack_raw, field="download_parts", max_length=40)
            except DownloadValidationError:
                crack_text = ""
            if crack_text:
                part["crack"] = crack_text
        out.append(part)
    if required and not out:
        raise DownloadValidationError("download_parts", "حداقل یک لینک دانلود لازم است.")
    return out


def validate_listing_payload(data: dict, *, require_parts: bool = True) -> dict:
    """Normalize and validate a listing payload. Returns the cleaned fields."""
    title = clean_text(clip_words(strip_steam_suffix(data.get("title")), TITLE_MAX),
                       field="title", min_length=TITLE_MIN, max_length=TITLE_MAX)
    kind = normalize_kind(data.get("kind"))
    summary = clean_text(data.get("summary"), field="summary", max_length=SUMMARY_MAX)
    description = clean_text(data.get("description"), field="description", max_length=DESCRIPTION_MAX, multiline=True)
    body = clean_text(data.get("body") or description, field="body",
                      min_length=BODY_MIN, max_length=BODY_MAX, multiline=True)
    # A listing now names its sources through the registry; the text is the fallback for a
    # listing that predates the join table, so it may be empty.
    source_site_name = clean_text(data.get("source_site_name") or data.get("source_site"),
                                  field="source_site_name", max_length=SOURCE_SITE_MAX)
    source_site_url = str(data.get("source_site_url") or "").strip()
    source_site_url = validate_url(source_site_url, field="source_site_url", allow_home=True) if source_site_url else ""
    logo_raw = str(data.get("source_site_logo") or "").strip()
    source_site_logo = validate_image_ref(logo_raw, field="source_site_logo") if logo_raw else ""
    # The author credit is a plain name an admin types; empty means the publisher's own name.
    contributor_name = clean_text(data.get("contributor_name"), field="contributor_name",
                                  max_length=CONTRIBUTOR_MAX)
    size_label = clean_text(data.get("file_size_label"), field="file_size_label", max_length=SIZE_LABEL_MAX)
    # A format token is a short upper-case label («RAR», «ZIP», «7Z»), trimmed and capped only.
    file_format = clean_text(data.get("file_format"), field="file_format", max_length=FORMAT_MAX).upper()
    # The version label is the publisher's own words: trimmed and length-capped, nothing more.
    version = clean_text(data.get("version"), field="version", max_length=VERSION_MAX)
    # The video field: only آپارات and یوتیوب, checked here and stored as the typed address
    # plus the provider and the embed address this server built (never copied from input).
    video_raw = str(data.get("video_url") or "").strip()
    try:
        video = resolve_video(video_raw)
    except VideoLinkError as exc:
        raise DownloadValidationError("video_url", exc.message) from None
    archive_password = clean_text(data.get("archive_password"), field="archive_password", max_length=PASSWORD_MAX)
    # Release 117: paid listing price in Toman; empty or 0 means free (NULL).
    price_raw = data.get("price_toman")
    price_toman = None
    if price_raw not in (None, "", "null"):
        try:
            price_toman = int(price_raw)
        except (TypeError, ValueError):
            raise DownloadValidationError("price_toman", "قیمت باید عدد صحیح به تومان باشد.") from None
        if price_toman <= 0:
            price_toman = None
        elif price_toman > 1_000_000_000:
            raise DownloadValidationError("price_toman", "قیمت خیلی بزرگ است.")
    return {
        "title": title,
        "kind": kind,
        "summary": summary,
        "description": description,
        "body": body,
        "source_site_name": source_site_name,
        "source_site_url": source_site_url,
        "source_site_logo": source_site_logo,
        "images": normalize_images(data.get("images")),
        "gallery_media": normalize_gallery_media(data.get("gallery_media")),
        "requirements_min": clean_text(data.get("requirements_min"), field="requirements_min",
                                       max_length=REQUIREMENTS_MAX, multiline=True),
        "requirements_recommended": clean_text(data.get("requirements_recommended"),
                                               field="requirements_recommended",
                                               max_length=REQUIREMENTS_MAX, multiline=True),
        "companies": normalize_companies(data.get("companies")),
        "download_parts": normalize_parts(data.get("download_parts"), required=require_parts),
        "archive_password": archive_password,
        "tags": normalize_tags(data.get("tags")),
        "contributor_name": contributor_name,
        "file_size_label": size_label,
        "file_format": file_format,
        "version": version,
        "video_url": video.url if video else "",
        "video_provider": video.provider if video else "",
        "video_embed": video.embed if video else "",
        # Release 108: the uploader's own AI disclosure checkbox.
        "ai_declared": bool(data.get("ai_declared")),
        # Release 117: paid price in Toman (None = free).
        "price_toman": price_toman,
    }


def tag_key(tag: str) -> str:
    """Tags are compared case-insensitively and without the trailing # marker."""
    return str(tag or "").strip().rstrip("#").strip().lower()


def related_ids(db, model, listing, *, kinds: tuple[str, ...], limit: int = 8) -> list[int]:
    """Ids of approved listings of the given kinds sharing a tag, plus pinned ids."""
    wanted = {tag_key(t) for t in (listing.tags or []) if tag_key(t)}
    found: list[int] = [int(x) for x in (listing.pinned_related or []) if isinstance(x, (int, str)) and str(x).isdigit()]
    candidates = (db.query(model)
                    .filter(model.status == "approved", model.id != listing.id, model.kind.in_(kinds))
                    .order_by(model.published_at.desc().nullslast(), model.id.desc())
                    .limit(200).all())
    for row in candidates:
        if row.id in found:
            continue
        if wanted and wanted & {tag_key(t) for t in (row.tags or [])}:
            found.append(row.id)
        if len(found) >= limit:
            break
    return found[:limit]
