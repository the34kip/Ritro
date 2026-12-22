"""Add a game by link: a small dependency-free reader for game pages (release 78).

Steam links go through the existing Steam import service. Any other site is read with
stdlib ``urllib`` + ``html.parser``: title, og/meta description, og:image, JSON-LD, main
paragraphs and genre/tag words. Each field is best-effort; the result lists what could not
be read in ``unread``. No game file is fetched; the page link becomes the game's source and
an Iranian download page also becomes an external download part. Short timeout, hard size
cap, private/loopback hosts refused.
"""
from __future__ import annotations

import difflib
import html
import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

from app.services import steam_import as steam
from app.services import url_guard
from app.services.downloads import (
    BANNED_HOST_SUFFIXES,
    BANNED_HOSTS,
    DownloadValidationError,
    validate_site_url,
)

FETCH_TIMEOUT_SECONDS = 12
MAX_HTML_BYTES = 3 * 1024 * 1024
TITLE_MAX = 120
SUMMARY_MAX = 240
DESCRIPTION_MAX = 600
BODY_MAX = 20000
TAGS_MAX = 12
TAG_MAX = 30
_USER_AGENT = "RitroHub/1.0 (game link reader)"
IRANIAN_DOWNLOAD_HOSTS = (
    "p30download.com", "p30day.com", "download.ir", "soft98.ir", "yasdl.com",
    "faragostar.com", "gamefa.com", "dlfars.ir", "irangamecenter.com", "gamein.ir",
    "parsidl.ir", "downloadha.com", "freedownload.ir", "sarzamin.ir", "asandl.com",
    "dlcenter.ir", "gamenet.ir", "ircg.ir", "bazidownload.ir", "par30games.net",
)
_TAG_BAD = re.compile(r"[^\w\u0600-\u06FF#+\-.\u200c ]+")
_TAG_SPLIT = re.compile(r"[,،;|/]+")
_PERSIAN = re.compile(r"[\u0600-\u06FF]")
_BLOCK_TAGS = frozenset({"script", "style", "noscript", "svg", "template", "iframe"})
_TEXT_BLOCKS = frozenset({"p", "li", "h1", "h2", "h3", "h4", "blockquote"})
_IMAGE_ATTRS = ("og:image", "twitter:image", "twitter:image:src")


class LinkImportError(ValueError):
    def __init__(self, message: str, code: str = "bad_url"):
        super().__init__(message)
        self.message = message
        self.code = code


def clip(text, limit: int) -> str:
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    cut = value[:limit]
    for mark in ("\n", ". ", " "):
        index = cut.rfind(mark)
        if index >= int(limit * 0.6):
            return cut[:index].rstrip()
    return cut.rstrip()


def _host_public(host: str, *, resolve: bool = True) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host or "." not in host:
        return False
    if host in BANNED_HOSTS or host.endswith(BANNED_HOST_SUFFIXES):
        return False
    if resolve:
        return url_guard.host_is_public(host)
    try:
        from ipaddress import ip_address
        if not ip_address(host).is_global:
            return False
    except ValueError:
        pass
    return True


def validate_source_url(raw) -> str:
    text = str(raw or "").strip()
    if not text:
        raise LinkImportError("لینک صفحهٔ بازی را بنویس.")
    try:
        return validate_site_url(text, field="url")
    except DownloadValidationError as exc:
        raise LinkImportError(exc.message) from None


def decode_html(raw: bytes, content_type: str = "") -> str:
    charset = ""
    match = re.search(r"charset=([A-Za-z0-9_\-]+)", content_type or "", re.IGNORECASE)
    if match:
        charset = match.group(1)
    if not charset:
        head = raw[:4096].decode("ascii", "ignore")
        meta = re.search(r"charset=[\"']?([A-Za-z0-9_\-]+)", head, re.IGNORECASE)
        if meta:
            charset = meta.group(1)
    for candidate in (charset, "utf-8", "windows-1256", "latin-1"):
        if not candidate:
            continue
        try:
            return raw.decode(candidate)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta = {}
        self.links = []
        self.paragraphs = []
        self.anchor_hints = []
        self.images = []
        self.jsonld = []
        self._in_title = False
        self._skip_depth = 0
        self._block_tag = ""
        self._block_text = []
        self._in_jsonld = False
        self._jsonld_text = []
        self.anchors = []
        self._anchor = None

    def handle_starttag(self, tag, attrs):
        tag = (tag or "").lower()
        data = {str(k or "").lower(): str(v or "") for k, v in (attrs or [])}
        if tag in _BLOCK_TAGS:
            self._skip_depth += 1
            return
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (data.get("property") or data.get("name") or "").strip().lower()
            content = (data.get("content") or "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif tag == "link":
            rel = (data.get("rel") or "").strip().lower()
            href = (data.get("href") or "").strip()
            if href and rel:
                self.links.append({"rel": rel, "href": href})
                if rel == "image_src":
                    self.images.append(href)
        elif tag == "img":
            src = (data.get("src") or data.get("data-src") or "").strip()
            if src:
                self.images.append(src)
        elif tag == "a":
            href = (data.get("href") or "").strip()
            if href and any(word in href.lower() for word in ("genre", "tag", "categor")):
                self.anchor_hints.append(href)
            if href:
                self._anchor = {"href": href, "text": [], "rel": data.get("rel", "")}
        elif tag == "script":
            if (data.get("type") or "").strip().lower() == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_text = []
        if tag in _TEXT_BLOCKS and self._skip_depth == 0:
            self._block_tag = tag
            self._block_text = []

    def handle_endtag(self, tag):
        tag = (tag or "").lower()
        if tag in _BLOCK_TAGS and self._skip_depth:
            self._skip_depth -= 1
            return
        if tag == "a" and self._anchor is not None:
            text = " ".join(" ".join(self._anchor["text"]).split())
            self.anchors.append({"href": self._anchor["href"], "text": text, "rel": self._anchor["rel"]})
            self._anchor = None
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_jsonld:
            self._in_jsonld = False
            raw = "".join(self._jsonld_text).strip()
            if raw:
                self.jsonld.append(raw)
            self._jsonld_text = []
        if tag == self._block_tag:
            text = " ".join("".join(self._block_text).split())
            if text:
                self.paragraphs.append(text)
            self._block_tag = ""
            self._block_text = []

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_text.append(data)
            return
        if self._skip_depth:
            return
        if self._in_title:
            self.title += data
        if self._anchor is not None:
            self._anchor["text"].append(data)
        if self._block_tag:
            self._block_text.append(data)


def _jsonld_fields(blocks: list[str]) -> dict:
    out: dict = {}
    for raw in blocks or []:
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError):
            continue
        stack = [payload]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
                continue
            if not isinstance(item, dict):
                continue
            if "@graph" in item:
                stack.append(item.get("@graph"))
            if isinstance(item.get("name"), str) and not out.get("name"):
                out["name"] = item["name"].strip()
            if isinstance(item.get("description"), str) and not out.get("description"):
                out["description"] = item["description"].strip()
            image = item.get("image")
            if image and not out.get("image"):
                if isinstance(image, str):
                    out["image"] = image.strip()
                elif isinstance(image, dict) and isinstance(image.get("url"), str):
                    out["image"] = image["url"].strip()
                elif isinstance(image, list) and image:
                    first = image[0]
                    if isinstance(first, str):
                        out["image"] = first.strip()
                    elif isinstance(first, dict) and isinstance(first.get("url"), str):
                        out["image"] = first["url"].strip()
            genre = item.get("genre")
            if genre and not out.get("genre"):
                if isinstance(genre, str):
                    out["genre"] = [genre]
                elif isinstance(genre, list):
                    out["genre"] = [str(value) for value in genre if str(value or "").strip()]
    return out


def _clean_tag(value: str) -> str:
    text = _TAG_BAD.sub(" ", html.unescape(str(value or ""))).strip()
    return " ".join(text.split())[:TAG_MAX].strip()


def clean_tags(values) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in values or []:
        for piece in _TAG_SPLIT.split(str(raw or "")):
            name = _clean_tag(piece)
            if len(name) < 2 or name.lower() in seen:
                continue
            seen.add(name.lower())
            out.append(name)
            if len(out) >= TAGS_MAX:
                return out
    return out


def _safe_image_url(value: str, base_url: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    resolved = urljoin(base_url, text)
    try:
        parts = urlsplit(resolved)
    except ValueError:
        return ""
    if (parts.scheme or "").lower() not in {"http", "https"}:
        return ""
    if not _host_public(parts.hostname or "", resolve=False):
        return ""
    return resolved


def parse_html(raw: bytes, content_type: str = "", base_url: str = "") -> dict:
    text = decode_html(raw, content_type)
    parser = _PageParser()
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        pass
    meta = parser.meta
    jsonld = _jsonld_fields(parser.jsonld)
    unread: list[str] = []
    title = (meta.get("og:title") or parser.title or jsonld.get("name") or "").strip()
    title = clip(" ".join(html.unescape(title).split()), TITLE_MAX)
    if not title:
        unread.append("عنوان")
    description_raw = (meta.get("og:description") or meta.get("description")
                       or jsonld.get("description") or "").strip()
    summary = clip(" ".join(html.unescape(description_raw).split()), SUMMARY_MAX)
    description = clip(" ".join(html.unescape(description_raw).split()), DESCRIPTION_MAX)
    paragraph_text = "\n\n".join(parser.paragraphs[:40])
    body_source = jsonld.get("description") or paragraph_text or description_raw
    body = clip(html.unescape(str(body_source or "")).replace("<", " ").replace(">", " "), BODY_MAX)
    if not summary:
        summary = clip(paragraph_text, SUMMARY_MAX)
    if not description:
        description = clip(paragraph_text, DESCRIPTION_MAX)
    if not body.strip():
        unread.append("توضیحات")
    image_candidates = [meta[key] for key in _IMAGE_ATTRS if meta.get(key)]
    if jsonld.get("image"):
        image_candidates.append(jsonld["image"])
    for link in parser.links:
        if link.get("rel") in {"image_src", "og:image"} and link.get("href"):
            image_candidates.append(link["href"])
    image_candidates.extend(parser.images[:24])
    image = ""
    for candidate in image_candidates:
        found = _safe_image_url(candidate, base_url)
        if found:
            image = found
            break
    if not image:
        unread.append("کاور")
    tag_sources: list[str] = []
    if meta.get("keywords"):
        tag_sources.append(meta["keywords"])
    tag_sources.extend(jsonld.get("genre") or [])
    for href in parser.anchor_hints[:20]:
        clean_href = unquote(href).split("?", 1)[-1].split("#", 1)[0]
        piece = clean_href.rsplit("/", 1)[-1]
        if "=" in piece:
            piece = piece.split("=", 1)[-1]
        if piece:
            tag_sources.append(piece)
    tags = clean_tags(tag_sources)
    if not tags:
        unread.append("ژانرها و برچسب‌ها")
    site_name = (meta.get("og:site_name") or "").strip()
    if not site_name and base_url:
        site_name = urlsplit(base_url).hostname or ""
    site_name = " ".join(site_name.replace("www.", "", 1).split())[:80]
    return {"title": title, "summary": summary, "description": description, "body": body,
            "image": image, "tags": tags, "site_name": site_name, "unread": unread,
            "anchors": parser.anchors[:400]}


def looks_iranian_download(url: str, title: str = "", text: str = "") -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if host.endswith(".ir"):
        return True
    for known in IRANIAN_DOWNLOAD_HOSTS:
        if host == known or host.endswith("." + known):
            return True
    combined = f"{title}\n{str(text or '')[:4000]}"
    return bool(_PERSIAN.search(combined) and "دانلود" in combined)


def _host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def is_steam_page(url: str) -> int | None:
    host = _host_of(url)
    if not (host == "steampowered.com" or host.endswith(".steampowered.com")
            or host == "steamcommunity.com" or host.endswith(".steamcommunity.com")):
        return None
    return steam.parse_appid(url)


def fetch_page(url: str, *, timeout: float = FETCH_TIMEOUT_SECONDS,
               max_bytes: int = MAX_HTML_BYTES) -> tuple[bytes, str, str]:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not _host_public(parts.hostname or ""):
        raise LinkImportError("لینک باید به یک سایت عمومی اشاره کند.", "bad_host")
    try:
        url_guard.validate_public_url(url)
    except url_guard.BlockedUrlError:
        raise LinkImportError("لینک باید به یک سایت عمومی اشاره کند.", "bad_host") from None
    request = urllib.request.Request(url, headers={
        "User-Agent": _USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.8,*/*;q=0.5",
        "Accept-Language": "fa,en;q=0.7",
    })
    try:
        with url_guard.open_public(request, timeout=timeout) as response:
            final_url = response.geturl() or url
            content_type = response.headers.get("Content-Type", "") or ""
            raw = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LinkImportError("صفحهٔ این لینک پیدا نشد.", "not_found") from None
        raise LinkImportError("این سایت به درخواست جواب درست نداد؛ یه بار دیگه امتحان کن.", "http_error") from None
    except LinkImportError:
        raise
    except url_guard.BlockedUrlError:
        raise LinkImportError("این لینک به یک آدرس داخلی هدایت شد و خوانده نشد.", "bad_host") from None
    except Exception:
        raise LinkImportError("به این لینک وصل نشدیم؛ اتصال یا آدرسش رو چک کن.", "network") from None
    if len(raw) > max_bytes:
        raw = raw[:max_bytes]
    if _host_of(final_url) != _host_of(url) and not _host_public(_host_of(final_url)):
        raise LinkImportError("این لینک به یک آدرس داخلی هدایت شد و خوانده نشد.", "bad_host")
    return raw, content_type, final_url


def read_link(url: str, *, get=None, steam_lookup=None, steam_cover=None) -> dict:
    clean_url = validate_source_url(url)
    unread: list[str] = []
    if is_steam_page(clean_url) is not None:
        lookup = steam_lookup or (lambda value: steam.lookup(value))
        cover_fn = steam_cover or (lambda appid, data: steam.download_cover(appid, data))
        result = lookup(clean_url)
        if not result.get("ok"):
            raise LinkImportError(str(result.get("error") or steam.MESSAGE_NETWORK),
                                  str(result.get("code") or "steam_error"))
        appid = result.get("appid")
        tags = steam.genre_tag_names(result.get("genres") or []) or clean_tags(result.get("genres") or [])
        if not tags:
            unread.append("ژانرها و برچسب‌ها")
        cover_url = ""
        cover = cover_fn(appid, result)
        if cover.get("ok"):
            cover_url = str(cover.get("cover_url") or "")
        else:
            unread.append("کاور")
        if not str(result.get("summary") or "").strip():
            unread.append("خلاصه")
        if not str(result.get("body") or "").strip():
            unread.append("توضیحات")
        return {
            "ok": True, "source": "steam", "appid": appid,
            "url": result.get("store_url") or clean_url, "source_url": clean_url,
            "title": clip(result.get("name") or "", TITLE_MAX),
            "summary": clip(result.get("summary") or "", SUMMARY_MAX),
            "description": clip(result.get("description") or result.get("summary") or "", DESCRIPTION_MAX),
            "body": clip(result.get("body") or result.get("description") or "", BODY_MAX),
            "image_url": cover_url, "image_local": bool(cover_url), "tags": tags,
            "banner_url": str(result.get("header_image") or result.get("capsule_imagev5") or result.get("capsule_image") or ""),
            "header_image": str(result.get("header_image") or ""),
            "logo_url": str(result.get("logo_url") or steam.logo_url(appid) if appid else ""),
            "genres": [str(v).strip() for v in (result.get("genres") or []) if str(v).strip()][:12],
            "developers": [str(v).strip() for v in (result.get("developers") or []) if str(v).strip()][:10],
            "publishers": [str(v).strip() for v in (result.get("publishers") or []) if str(v).strip()][:10],
            "site_name": "Steam",
            "requirements_min": str(result.get("requirements_min") or ""),
            "requirements_recommended": str(result.get("requirements_recommended") or ""),
            "screenshots": list(result.get("screenshots") or []),
            "trailers": list(result.get("trailers") or []),
            "unread": unread, "iranian": False,
        }
    if get is not None:
        raw = get(clean_url)
        content_type, final_url = "text/html; charset=utf-8", clean_url
        if isinstance(raw, tuple):
            raw, content_type, final_url = raw
    else:
        raw, content_type, final_url = fetch_page(clean_url)
    parsed = parse_html(raw, content_type, final_url or clean_url)
    requirements_min = ""
    requirements_recommended = ""
    metadata: dict = {}
    download_groups: list[dict] = []
    body = parsed["body"]
    description = parsed["description"]
    post_description = ""
    if is_par30_page(final_url or clean_url):
        try:
            post = read_par30_post(raw, content_type, final_url or clean_url)
        except Exception:
            post = {}
        post_description = str(post.get("description") or "").strip()
        if post_description:
            body = clip(str(post.get("body") or post_description), BODY_MAX)
            description = clip(post_description, DESCRIPTION_MAX)
        requirements_min = post.get("requirements_min") or ""
        requirements_recommended = post.get("requirements_recommended") or ""
        metadata = post.get("metadata") or {}
        download_groups = post.get("download_groups") or []
        archive_password = str(post.get("archive_password") or "")[:120]
        version = str(post.get("version") or "")[:40]
    else:
        archive_password = ""
        version = ""
    return {
        "ok": True, "source": "generic", "url": clean_url, "source_url": clean_url,
        "title": parsed["title"],
        "summary": (clip(post_description.split("\n", 1)[0], SUMMARY_MAX)
                    if is_par30_page(final_url or clean_url) and post_description
                    else parsed["summary"]),
        "description": description, "body": body,
        "image_url": parsed["image"], "image_local": False, "tags": parsed["tags"],
        "site_name": parsed["site_name"] or _host_of(clean_url),
        "requirements_min": requirements_min,
        "requirements_recommended": requirements_recommended,
        "metadata": metadata, "download_groups": download_groups,
        "archive_password": archive_password, "version": version,
        "unread": parsed["unread"],
        "iranian": looks_iranian_download(clean_url, parsed["title"], parsed["body"]),
    }


__all__ = [
    "GAMEQ_CATEGORIES", "GAMEQ_SOURCE_NAME", "IRANIAN_DOWNLOAD_HOSTS", "LinkImportError",
    "clean_tags", "clip", "fetch_page", "gameq_list_page", "is_steam_page",
    "looks_iranian_download", "parse_html", "parse_requirements", "read_gameq_post",
    "read_link", "read_par30_post", "is_par30_page", "par30_description",
    "par30_download_groups", "par30_metadata", "par30_requirement_sections",
    "format_requirements", "validate_source_url", "clean_description_paragraphs",
    "detect_crack", "detect_size", "detect_version", "edition_label",
    "dedupe_requirement_fields", "fix_mojibake", "par30_password", "par30_notes",
    "append_notes_footer",
]


# --- GameQ bulk crawler (release 78) ------------------------------------------------

GAMEQ_BASE = "https://gameq.ir"
GAMEQ_SOURCE_NAME = "GameQ"
GAMEQ_CATEGORIES = (
    ("https://gameq.ir/category/download/download-game/", "game"),
    ("https://gameq.ir/category/farsi-saz-game/", "localization"),
)
_GAMEQ_SKIP_PARTS = ("/category/", "/tag/", "/page/", "/author/", "/wp-",
                     "/feed", "/wp-content", "/wp-json", "/?s=", "/search")
_GAMEQ_PAGE_RE = re.compile(r"/page/(\d+)/?$")


def _gameq_host_ok(url: str) -> bool:
    host = _host_of(url)
    return host in {"gameq.ir", "www.gameq.ir"}


def gameq_list_page(raw: bytes, content_type: str = "", base_url: str = "") -> dict:
    """Posts and the next page link from one GameQ category page."""
    parsed = parse_html(raw, content_type, base_url)
    posts: list[dict] = []
    seen: set[str] = set()
    page_links: list[tuple[int, str]] = []
    anchors = parsed.get("anchors") or []
    for anchor in anchors:
        href = str(anchor.get("href") or "").strip()
        if not href:
            continue
        url = urljoin(base_url, href)
        if not _gameq_host_ok(url):
            continue
        parts = urlsplit(url)
        path = parts.path or "/"
        lower = path.lower()
        match = _GAMEQ_PAGE_RE.search(path)
        if match:
            page_links.append((int(match.group(1)), url))
            continue
        if any(part in lower for part in _GAMEQ_SKIP_PARTS):
            continue
        if re.search(r"\.(jpg|jpeg|png|webp|gif|zip|rar|pdf|css|js)$", lower):
            continue
        segments = [seg for seg in path.split("/") if seg]
        if not segments or len(segments) > 2:
            continue
        clean_url = f"https://gameq.ir/{'/'.join(segments)}/"
        if clean_url in seen:
            continue
        seen.add(clean_url)
        title = " ".join(str(anchor.get("text") or "").split())
        if len(title) < 2:
            title = segments[-1].replace("-", " ")
        posts.append({"url": clean_url, "title": title[:120]})
    current = 1
    m = _GAMEQ_PAGE_RE.search(urlsplit(base_url).path)
    if m:
        current = int(m.group(1))
    next_url = ""
    for number, url in page_links:
        if number == current + 1:
            next_url = url
            break
    if not next_url:
        for anchor in anchors:
            href = str(anchor.get("href") or "")
            text = str(anchor.get("text") or "").strip()
            if href and _GAMEQ_PAGE_RE.search(urlsplit(urljoin(base_url, href)).path):
                if any(word in text for word in ("بعدی", "بعد", "Next", "»", ">")):
                    next_url = urljoin(base_url, href)
                    break
    return {"posts": posts, "next": next_url}


def read_gameq_post(raw: bytes, content_type: str = "", base_url: str = "") -> dict:
    """One GameQ post page as listing fields; categories/genres become tags."""
    parsed = parse_html(raw, content_type, base_url)
    tags = list(parsed.get("tags") or [])
    for anchor in parsed.get("anchors") or []:
        href = str(anchor.get("href") or "").lower()
        rel = str(anchor.get("rel") or "").lower()
        text = str(anchor.get("text") or "").strip()
        if not text:
            continue
        if ("/category/" in href or "/tag/" in href or "category" in rel or "tag" in rel) and len(text) <= 40:
            tags.append(text)
    tags = clean_tags(tags)
    if not tags:
        parsed["unread"].append("ژانرها و برچسب‌ها")
    return {
        "title": parsed["title"], "summary": parsed["summary"],
        "description": parsed["description"], "body": parsed["body"],
        "image": parsed["image"], "tags": tags,
        "site_name": GAMEQ_SOURCE_NAME, "unread": parsed["unread"],
        "url": base_url,
    }


# --- Par30Games post reader (release 108) -------------------------------------------
# Adapted from the owner's inbox/2026-12-21/test_steam.py into the project's dependency-
# free stdlib reader (urllib + html.parser). It reads one Par30Games game page for the
# description paragraphs (skipping sidebar/widget blocks), the minimum and recommended
# system requirements (flexible Persian/English labels) and the download tab groups.

_PAR30_SITE_HOSTS = ("par30games.net", "www.par30games.net")
_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
    "param", "source", "track", "wbr",
})
_SIDEBAR_CLASSES = frozenset({
    "necessapp", "software-app", "infodl", "buttondl-tab", "related-posts", "widget",
    "sidebar", "gallery-item", "wp-caption", "moreapp", "post-navigation", "comments-area",
})
_PAR30_SKIP_TEXT_TAGS = frozenset({"script", "style", "noscript", "svg", "template", "iframe"})
_PAR30_BLOCK_TEXT = frozenset({
    "p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "div", "section", "article", "br",
    "tr", "td", "th", "blockquote", "ul", "ol", "table",
})
_PAR30_DESC_STOP = ("لینک های دانلود", "لینک‌های دانلود", "راهنمای نصب", "چگونه بازي",
                    "چگونه بازی", "دانلود درایور", "دانلود نرم افزار", "حداقل سیستم",
                    "سیستم پیشنهادی", "تصاویری از محیط بازی")
# Par30Games boilerplate that wraps every download page: download-manager and archive
# instructions, the archive password line, anti-virus notes, traffic and report-form
# text. None of it is a game description.
_PAR30_BOILERPLATE = (
    "در ادامه برای دانلود", "همراه باشید", "اگر نرم افزار مدیریت دانلود ندارید",
    "مدیریت دانلود", "IDM", "FlashGet", "به روی عبارت", "منتظر بمانید تا پنجره",
    "فایل های قرار داده شده برای دانلود", "خارج سازی فایل", "Winrar", "WinRAR",
    "چنانچه در مقابل لینک دانلود", "کلمه رمز", "par30game.ir", "پیغام CRC", "CRC",
    "فایل های کرک", "آنتی ویروس", "زیر دامنه های پارسی گیم", "ترافیک داخلی",
    "195.cra.ir", "فرم شکایت", "ایمیل شما (الزامی)", "لینک های مشکل دار", "گزارش مشکل",
    "لطفا یک گزینه را انتخاب کنید", "لطفاً یک گزینه را انتخاب کنید", "مغایر شئونات",
    "پیشنهاد می‌کنیم بازی‌های", "پیشنهاد میکنیم بازیهای", "تصاویری از محیط بازی",
    "تمامی زیر دامنه", "ارتباطات رادیویی",
)
_PAR30_ANNOUNCE_RE = re.compile(r"^دانلود\s+بازی\b.{0,90}$")
_PAR30_DESC_HEADING_RE = re.compile(r"^(?:توضیحات|توضیحات بازی|معرفی بازی|داستان بازی)\s*[:：]?$")
_PAR30_QUICK_GUIDE_RE = re.compile(r"راهنمای\s*سریع")
_MOJIBake_RUN = re.compile(
    r"(?:[\u0080-\u00ff\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc"
    r"\u2013\u2014\u2018-\u201a\u201c-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a"
    r"\u20ac\u2122]){2,}"
)
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# Scene / repack group names that show up in download link names and versions.
_CRACK_NAMES = (
    "DARKSiDERS", "RUNE", "CODEX", "Goldberg", "FitGirl", "ElAmigos", "PLAZA", "DODI",
    "OnlineFix", "TENOKE", "SKIDROW", "EMPRESS", "Hoodlum", "TiNYiSO", "PROPHET",
    "STEAMPUNKS", "Masquerade", "BlackBox", "RG Mechanics", "RG GAMER", "Simplex",
    "Chovka", "xatab", "KaOs", "ALI213", "CPY", "FLT", "GOG", "RAZOR", "Rld!", "P2P",
)
_CRACK_PATTERNS = tuple(
    (name, re.compile(r"(?<![A-Za-z0-9])"
                      + re.escape(name).replace("\\ ", r"[\s_-]+")
                      + r"(?![A-Za-z0-9])", re.IGNORECASE))
    for name in sorted(_CRACK_NAMES, key=len, reverse=True)
)
_VERSION_PATTERNS = (
    (re.compile(r"(?i)(?<![a-z0-9])v(?:er(?:sion)?)?\.?\s*(\d+(?:\.\d+){0,3}[a-z]?)(?![a-z0-9])"),
     lambda m: "v" + m.group(1)),
    (re.compile(r"(?i)(?<![a-z0-9])(?:version|نسخه)\s*(?:ی\s*)?(?:بازی\s*)?(?:v\.?\s*)?"
                r"(\d+(?:\.\d+){0,3}[a-z]?)(?![a-z0-9])"),
     lambda m: "v" + m.group(1)),
    (re.compile(r"(?i)(?<![a-z0-9])(?:update|آپدیت)\s*#?\s*(\d+(?:\.\d+)*)"),
     lambda m: "Update " + m.group(1)),
    (re.compile(r"(?i)(?<![a-z0-9])(?:build|بیلد)\s*#?\s*(\d{3,})"),
     lambda m: "Build " + m.group(1)),
)
_SIZE_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(gb|mb|گیگابایت|مگابایت|گیگ|مگ)")

_MIN_LABELS = ("حداقل سیستم موردنیاز", "حداقل سیستم مورد نیاز", "حداقل سیستم",
               "minimum system requirements", "minimum requirements", "minimum:")
_REC_LABELS = ("سیستم پیشنهادی مورد نیاز", "سیستم پیشنهادی",
               "recommended system requirements", "recommended requirements", "recommended:")
_REQ_END_MARKERS = ("سیستم پیشنهادی", "حداقل سیستم", "recommended", "minimum",
                    "لینک های دانلود", "لینک‌های دانلود", "راهنمای نصب", "دانلود بازی",
                    "تصاویری از محیط بازی", "کلمه رمز", "پیشنهاد می‌کنیم")
_REQ_FIELDS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("os", ("os", "operating system", "سیستم عامل", "ویندوز"), "OS"),
    ("processor", ("processor", "cpu", "پردازنده"), "Processor"),
    ("memory", ("memory", "ram", "حافظه"), "Memory"),
    ("graphics", ("graphics", "video card", "gpu", "کارت گرافیک"), "Graphics"),
    ("directx", ("directx", "direct x", "dx"), "DirectX"),
    ("network", ("network", "broadband internet connection", "internet connection",
                 "شبکه", "اینترنت"), "Network"),
    ("storage", ("storage", "hard drive", "hard disk", "disk space", "فضای ذخیره",
                 "فضای ذخیره سازی", "فضای ذخیره‌سازی", "فضای موردنیاز", "فضای مورد نیاز",
                 "فضای هارد", "هارد دیسک"), "Storage"),
)
_REQ_ORDER = ("os", "processor", "memory", "graphics", "directx", "network", "storage")
_REQ_KEYWORD_MAP = {
    keyword.casefold(): field
    for field, keywords, _label in _REQ_FIELDS
    for keyword in keywords
}
_REQ_LABEL_RE = re.compile(
    r"(?i)(?<![\w])("
    + "|".join(re.escape(k) for k in sorted(_REQ_KEYWORD_MAP, key=len, reverse=True))
    + r")\s*[:：]"
)
_PAR30_META_LABELS = (
    ("تاریخ به روزرسانی", "last_update"), ("تاریخ به‌روزرسانی", "last_update"),
    ("آخرین به‌روزرسانی", "last_update"), ("تاریخ انتشار", "release_date"),
    ("حجم", "file_size"), ("منبع", "source"),
)


def fix_mojibake(text) -> str:
    """Repair UTF-8 text that was decoded as cp1252 / latin-1 («Ø¯Ø§Ù†…»)."""
    value = str(text or "")
    if not value or not _MOJIBake_RUN.search(value):
        return value

    def repair(match):
        chunk = match.group(0)
        for encoding in ("cp1252", "latin-1"):
            try:
                return chunk.encode(encoding).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        return chunk

    return _MOJIBake_RUN.sub(repair, value)


def _latin_digits(value) -> str:
    return str(value or "").translate(_PERSIAN_DIGITS)


def detect_crack(text) -> str:
    """The repack / scene group name found in a link, filename or version label."""
    value = str(text or "")
    if not value.strip():
        return ""
    best = ""
    best_pos = -1
    for name, pattern in _CRACK_PATTERNS:
        found = pattern.search(value)
        if found and (best_pos < 0 or found.start() < best_pos):
            best_pos = found.start()
            best = name
    return best


def detect_version(text) -> str:
    """Game version from text: «v1.2.3», «Update 5», «Build 12345», «نسخه 1.4»."""
    value = _latin_digits(fix_mojibake(str(text or "")))
    if not value.strip():
        return ""
    # «DirectX: Version 11» is a requirement, not the game version.
    value = re.sub(r"(?i)directx\s*[:：]?\s*version\s*\d+(?:\.\d+)*", " ", value)
    best = None
    for pattern, formatter in _VERSION_PATTERNS:
        found = pattern.search(value)
        if found and (best is None or found.start() < best[0]):
            best = (found.start(), formatter(found))
    return best[1] if best else ""


def detect_size(text) -> str:
    """The first file size shown in text, normalised to «<n> GB» / «<n> MB»."""
    value = _latin_digits(str(text or ""))
    found = _SIZE_RE.search(value)
    if not found:
        return ""
    unit = found.group(2).casefold()
    out = "GB" if unit in ("gb", "گیگ", "گیگابایت") else "MB"
    return f"{found.group(1)} {out}"


def edition_label(version: str = "", crack: str = "", size: str = "",
                  fallback: str = "") -> str:
    """One download edition as «<version> - <crack> - <size>», or the raw label."""
    parts: list[str] = []
    for item in (version, crack, size):
        text = str(item or "").strip()
        if text and text.casefold() not in {part.casefold() for part in parts}:
            parts.append(text)
    if parts:
        return " - ".join(parts)
    return " ".join(str(fallback or "").split()).strip()


def _collapse_repeated_value(value: str) -> str:
    text = " ".join(str(value or "").split())
    match = re.match(r"^(.{4,}?)\s+\1$", text)
    return match.group(1).strip() if match else text


def _dedupe_paragraphs(paragraphs: list[str]) -> list[str]:
    out: list[str] = []
    keys: list[str] = []
    for raw in paragraphs or []:
        text = " ".join(str(raw or "").split()).strip()
        if not text:
            continue
        key = re.sub(r"[\s\u200c]+", " ", text.casefold())
        key = re.sub(r"[^\w\u0600-\u06FF ]+", "", key).strip()
        if not key or key in keys:
            continue
        duplicate = False
        for other in keys:
            if len(key) >= 40 and len(other) >= 40:
                if key in other or other in key:
                    duplicate = True
                    break
                if difflib.SequenceMatcher(None, key, other).ratio() >= 0.88:
                    duplicate = True
                    break
        if duplicate:
            continue
        keys.append(key)
        out.append(text)
    return out


def clean_description_paragraphs(text) -> str:
    """The real game description paragraphs only, one paragraph per line pair.

    Drops the «دانلود بازی … برای کامپیوتر» announcement, related-games promo, the
    download-manager / Winrar / password / report-form boilerplate, and cuts at the
    requirements or «تصاویری از محیط بازی» heading. Repeated (including English)
    blurbs keep one copy. Paragraphs are separated by a blank line.
    """
    value = fix_mojibake(str(text or ""))
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    lines = [" ".join(line.split()).strip() for line in value.split("\n")]
    start = 0
    for index, line in enumerate(lines):
        if line and _PAR30_DESC_HEADING_RE.match(line):
            start = index + 1
            break
    paragraphs: list[str] = []
    for line in lines[start:]:
        if not line:
            continue
        if any(marker in line for marker in _PAR30_DESC_STOP):
            break
        if any(marker in line for marker in _PAR30_BOILERPLATE):
            continue
        if _PAR30_ANNOUNCE_RE.match(line) and len(line) <= 90:
            continue
        line = line.strip(" -–—|")
        if len(line) < 15:
            continue
        paragraphs.append(line)
    return "\n\n".join(_dedupe_paragraphs(paragraphs)[:40])


def par30_password(full_text) -> str:
    """The archive password printed on a Par30Games page («www.par30game.ir»)."""
    text = fix_mojibake(str(full_text or ""))
    for line in text.split("\n"):
        if not any(word in line for word in ("کلمه رمز", "رمز فایل", "رمز عبور", "password")):
            continue
        found = re.search(r"(?:عبارت|رمز\s*فایل|رمز)\s*(?:[:：]|برابر|است)?\s*"
                          r"([A-Za-z0-9][A-Za-z0-9._\-/@]{2,})", line, re.IGNORECASE)
        if found:
            token = found.group(1).strip(".,;")
            if "." in token or len(token) >= 4:
                return token[:120]
        found = re.search(r"(www\.[A-Za-z0-9.\-]+|[A-Za-z0-9\-]+\.(?:ir|com|net|org))", line)
        if found:
            return found.group(1)[:120]
    return ""


def par30_quick_notes(full_text) -> str:
    """The lines under a «راهنمای سریع» heading, boilerplate left out."""
    text = fix_mojibake(str(full_text or ""))
    lines = [" ".join(item.split()).strip() for item in text.split("\n")]
    start = -1
    for index, line in enumerate(lines):
        if _PAR30_QUICK_GUIDE_RE.search(line):
            start = index + 1
            break
    if start < 0:
        return ""
    out: list[str] = []
    for line in lines[start:]:
        if not line:
            continue
        if any(marker in line for marker in (
                "کلمه رمز", "لینک های دانلود", "لینک‌های دانلود", "حداقل سیستم",
                "گزارش مشکل", "ایمیل شما", "فرم شکایت")):
            break
        if any(marker in line for marker in _PAR30_BOILERPLATE):
            continue
        out.append(line)
        if sum(len(item) for item in out) >= 700:
            break
    return "\n".join(out)[:900].strip()


def par30_notes(full_text) -> dict:
    return {"password": par30_password(full_text), "notes": par30_quick_notes(full_text)}


def append_notes_footer(body, notes) -> str:
    """Attach «راهنمای سریع» notes as a footer on the listing body."""
    base = str(body or "").strip()
    extra = str(notes or "").strip()
    if not extra:
        return base
    footer = "راهنمای سریع:\n" + extra
    return f"{base}\n\n{footer}" if base else footer


def _clean_req_value(value) -> str:
    text = " ".join(str(value or "").replace("\u00a0", " ").split())
    text = re.sub(r"^[\s:\-–—|,;]+", "", text)
    text = re.sub(r"[\s;|,]+$", "", text).strip()
    if len(text) > 160:
        text = text[:160].rsplit(" ", 1)[0].strip()
    if len(text) < 2:
        return ""
    low = text.casefold()
    if low in {"and operating system", "operating system", "and", "or newer", "bit",
               "version", "required"}:
        return ""
    return text


def dedupe_requirement_fields(fields: dict, *, previous: dict | None = None) -> dict:
    """Unique requirement fields: repeated values and values already in `previous` drop."""
    if not isinstance(fields, dict):
        return {}
    previous_values = set()
    if isinstance(previous, dict):
        previous_values = {
            _collapse_repeated_value(str(value or "")).casefold()
            for value in previous.values() if str(value or "").strip()
        }
    seen: set[str] = set()
    out: dict[str, str] = {}
    for key in _REQ_ORDER:
        value = _collapse_repeated_value(str(fields.get(key) or ""))
        if not value:
            continue
        folded = value.casefold()
        if folded in seen or folded in previous_values:
            continue
        seen.add(folded)
        out[key] = value
    for key, raw in fields.items():
        if key in _REQ_ORDER or key in out:
            continue
        value = _collapse_repeated_value(str(raw or ""))
        if not value or value.casefold() in seen or value.casefold() in previous_values:
            continue
        seen.add(value.casefold())
        out[key] = value
    return out


class _Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict | None = None, parent: "_Node | None" = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list = []
        self.parent = parent

    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def text(self) -> str:
        parts: list[str] = []
        for child in self.children:
            parts.append(child if isinstance(child, str) else child.text())
        return " ".join(" ".join(parts).split())

    def iter(self):
        for child in self.children:
            if isinstance(child, _Node):
                yield child
                yield from child.iter()

    def find_all(self, tag: str | None = None, cls: str | None = None) -> list["_Node"]:
        out: list[_Node] = []
        for node in self.iter():
            if tag and node.tag != tag:
                continue
            if cls and cls not in node.classes():
                continue
            out.append(node)
        return out

    def in_sidebar(self) -> bool:
        node: _Node | None = self
        while node is not None:
            if node.classes() & _SIDEBAR_CLASSES:
                return True
            node = node.parent
        return False


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        tag = (tag or "").lower()
        data = {str(k or "").lower(): str(v if v is not None else "") for k, v in (attrs or [])}
        node = _Node(tag, data, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in _VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        tag = (tag or "").lower()
        data = {str(k or "").lower(): str(v if v is not None else "") for k, v in (attrs or [])}
        self.stack[-1].children.append(_Node(tag, data, self.stack[-1]))

    def handle_endtag(self, tag):
        tag = (tag or "").lower()
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def _build_tree(text: str) -> _Node:
    builder = _TreeBuilder()
    try:
        builder.feed(text)
        builder.close()
    except Exception:
        pass
    return builder.root


def _node_text(node: _Node) -> str:
    if node.tag in _PAR30_SKIP_TEXT_TAGS:
        return ""
    parts: list[str] = []
    for child in node.children:
        if isinstance(child, str):
            parts.append(child)
        else:
            parts.append(_node_text(child))
    return " ".join(" ".join(parts).split())


def _par30_text_lines(root: _Node) -> str:
    """Visible page text, one block per line (scripts, styles and hidden blocks skipped)."""
    out: list[str] = []

    def walk(node: _Node):
        if node.tag in _PAR30_SKIP_TEXT_TAGS:
            return
        has_block_desc = any(sub.tag in _PAR30_BLOCK_TEXT for sub in node.iter())
        if node.tag in _PAR30_BLOCK_TEXT and not has_block_desc:
            text = _node_text(node)
            if text:
                out.append(text)
            return
        direct = " ".join(str(child).strip() for child in node.children
                          if isinstance(child, str) and str(child).strip())
        if direct:
            out.append(" ".join(direct.split()))
        for child in node.children:
            if isinstance(child, _Node):
                walk(child)

    walk(root)
    return "\n".join(line for line in out if line)


def is_par30_page(url: str) -> bool:
    host = _host_of(url)
    if host in _PAR30_SITE_HOSTS:
        return True
    return any(host.endswith("." + site) for site in ("par30games.net",))


def par30_description(root: _Node) -> str:
    """Article paragraphs of a Par30Games page, sidebar/widget blocks left out."""
    candidates: list[_Node] = []
    for node in root.iter():
        if node.tag == "article" or (node.classes() & {"entry-content", "post-content",
                                                       "single-content"}) or node.tag == "main":
            candidates.append(node)
    best: _Node | None = None
    best_score = 0
    for node in candidates:
        if node.in_sidebar():
            continue
        paragraphs = [p for p in node.find_all("p") if not p.in_sidebar()]
        has_h1 = 1 if node.find_all("h1") else 0
        score = len(paragraphs) * 2 + has_h1 * 5
        if score > best_score:
            best_score = score
            best = node
    if best is None or best_score < 3:
        return ""
    parts: list[str] = []
    for node in best.iter():
        if node.tag not in {"p", "h2", "h3", "h4"}:
            continue
        if node.in_sidebar():
            continue
        text = node.text().strip()
        if not text:
            continue
        if any(marker in text for marker in _PAR30_DESC_STOP):
            break
        parts.append(text)
    return clean_description_paragraphs("\n".join(parts))


def par30_requirement_sections(full_text: str) -> tuple[str, str]:
    """Return (minimum_text, recommended_text) cut from the page's visible text."""
    text = fix_mojibake(str(full_text or ""))
    low = text.lower()

    def find_section(labels, skip_markers=()):
        for label in labels:
            index = low.find(label.lower())
            if index < 0:
                continue
            start = index + len(label)
            end = len(text)
            for marker in _REQ_END_MARKERS:
                if marker.lower() in skip_markers:
                    continue
                marker_index = low.find(marker.lower(), start)
                if marker_index >= 0 and marker_index < end:
                    end = marker_index
            return text[start:min(end, start + 2000)]
        return ""

    min_text = find_section(_MIN_LABELS, skip_markers={"حداقل سیستم", "minimum", "minimum:"})
    rec_text = find_section(_REC_LABELS, skip_markers={"سیستم پیشنهادی", "recommended",
                                                       "recommended:"})
    return min_text, rec_text


def parse_requirements(block: str) -> dict:
    """Flexible parse of a requirement block into known fields.

    Handles inline colon-labelled text on one line («OS : Windows 7 Processor: 64 bit
    Memory: 2 GB RAM …») as well as one-field-per-line blocks, skips preamble like
    «Requires a 64-bit processor and operating system», and drops repeated values.
    """
    if not block:
        return {}
    text = fix_mojibake(str(block)).replace("\u00a0", " ").replace("\u200c", " ")
    result: dict[str, str] = {}
    seen_values: set[str] = set()

    def store(field: str, raw_value: str) -> None:
        if field in result:
            return
        value = _clean_req_value(raw_value)
        if not value:
            return
        folded = value.casefold()
        if folded in seen_values:
            return
        result[field] = value
        seen_values.add(folded)

    for raw_line in text.split("\n"):
        line = " ".join(raw_line.split()).strip()
        if not line or len(line) > 500:
            continue
        matches = list(_REQ_LABEL_RE.finditer(line))
        if matches:
            for index, match in enumerate(matches):
                field = _REQ_KEYWORD_MAP.get(match.group(1).casefold())
                if not field:
                    continue
                end = matches[index + 1].start() if index + 1 < len(matches) else len(line)
                store(field, line[match.end():end])
            continue
        low = line.casefold()
        for field, keywords, _label in _REQ_FIELDS:
            if field in result:
                continue
            for keyword in keywords:
                kw = keyword.casefold()
                if kw.isascii():
                    found = re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", low)
                    if not found:
                        continue
                    found_at = found.start()
                    tail_start = found.end()
                else:
                    found_at = low.find(kw)
                    if found_at < 0:
                        continue
                    tail_start = found_at + len(kw)
                if found_at > 6:
                    continue
                store(field, line[tail_start:])
                if field in result:
                    break
    return dedupe_requirement_fields(result)


def format_requirements(fields: dict) -> str:
    """Known requirement fields as unique listing text lines (canonical English labels)."""
    if not isinstance(fields, dict) or not fields:
        return ""
    clean = dedupe_requirement_fields(fields)
    labels = {key: label for key, _keywords, label in _REQ_FIELDS}
    lines = [f"{labels.get(key, key)}: {str(clean[key]).strip()}"
             for key in _REQ_ORDER if str(clean.get(key) or "").strip()]
    for key, raw in clean.items():
        if key in _REQ_ORDER:
            continue
        text = str(raw or "").strip()
        if text:
            lines.append(f"{labels.get(key, key)}: {text}")
    return "\n".join(lines)


def par30_metadata(root: _Node, full_text: str | None = None) -> dict:
    """Page metadata: last update, release date, file size, source and rating."""
    text = full_text if full_text is not None else _par30_text_lines(root)
    meta: dict = {}
    for label, key in _PAR30_META_LABELS:
        if key in meta:
            continue
        match = re.search(rf"{re.escape(label)}\s*:\s*([^\n]+)", text)
        if match:
            meta[key] = match.group(1).strip()
    for node in root.find_all("span", cls="rate_star"):
        raw = str(node.attrs.get("r") or node.attrs.get("data-r") or "").strip()
        if raw:
            meta["rating"] = raw
            break
    return meta


def par30_download_groups(root: _Node) -> list[dict]:
    """Download tab groups as editions: version + crack + size, same-edition parts merged."""
    merged: list[dict] = []
    by_key: dict[tuple[str, str], dict] = {}
    for tab in root.find_all(cls="buttondl-tab"):
        for content in tab.find_all(cls="tab-content"):
            for child in content.children:
                if not isinstance(child, _Node) or child.tag != "div":
                    continue
                version_raw = ""
                for bold in child.find_all("b"):
                    title = str(bold.attrs.get("data-title") or "").strip() or bold.text.strip()
                    if title:
                        version_raw = title
                        break
                group_text = child.text()
                urls: list[str] = []
                hints: list[str] = []
                for anchor in child.find_all("a"):
                    href = str(anchor.attrs.get("href") or "").strip()
                    if not href:
                        continue
                    low = href.lower()
                    if ".rar" in low or ".zip" in low or ".7z" in low or "pgupgame" in low:
                        if href not in urls:
                            urls.append(href)
                        text = anchor.text().strip()
                        if text:
                            hints.append(text)
                if not urls:
                    continue
                hint_text = " ".join(hints)
                url_text = " ".join(urls)
                version = (detect_version(version_raw) or detect_version(hint_text)
                           or detect_version(url_text) or detect_version(group_text))
                crack = detect_crack(" ".join((version_raw, hint_text, url_text)))
                size = (detect_size(version_raw) or detect_size(hint_text)
                        or detect_size(group_text))
                label = edition_label(version, crack, size, fallback=version_raw)
                key = (version.casefold(), crack.casefold()) if (version or crack) \
                    else ("raw", label.casefold())
                existing = by_key.get(key)
                if existing is not None:
                    for url in urls:
                        if url not in existing["urls"]:
                            existing["urls"].append(url)
                    if not existing.get("size") and size:
                        existing["size"] = size
                    continue
                group = {"version": label[:120], "label": label[:120], "crack": crack,
                         "version_number": version, "size": size, "urls": list(urls)}
                by_key[key] = group
                merged.append(group)
    return merged


def read_par30_post(raw: bytes, content_type: str = "", base_url: str = "") -> dict:
    """One Par30Games game page as the fields a listing can use (pure, no network)."""
    text = decode_html(raw, content_type)
    root = _build_tree(text)
    full_text = _par30_text_lines(root)
    title = ""
    h1 = next(iter(root.find_all("h1")), None)
    if h1 is not None:
        title = h1.text().strip()
        title = re.sub(r"^دانلود بازی\s+", "", title)
        title = re.sub(r"\s+برای\s+.*$", "", title, flags=re.I).strip()
    description = par30_description(root)
    if not description:
        description = clean_description_paragraphs(full_text)
    min_text, rec_text = par30_requirement_sections(full_text)
    min_fields = parse_requirements(min_text)
    rec_fields = dedupe_requirement_fields(parse_requirements(rec_text), previous=min_fields)
    groups = par30_download_groups(root)
    rendered_groups: list[dict] = []
    seen_groups: dict[str, dict] = {}
    for group in groups:
        urls = [urljoin(base_url, url) if base_url else url for url in group["urls"]]
        version = str(group.get("version_number") or "")
        crack = str(group.get("crack") or "")
        size = str(group.get("size") or "")
        combined = " ".join([str(group.get("label") or ""), " ".join(urls)])
        if not version:
            version = detect_version(combined)
        if not crack:
            crack = detect_crack(combined)
        if not size:
            size = detect_size(combined)
        label = edition_label(version, crack, size, fallback=str(group.get("version") or ""))
        entry = {"version": label, "label": label, "crack": crack,
                 "version_number": version, "size": size, "urls": urls}
        key = f"{version.casefold()}|{crack.casefold()}" if (version or crack) else ""
        if key and key in seen_groups:
            for url in urls:
                if url not in seen_groups[key]["urls"]:
                    seen_groups[key]["urls"].append(url)
            continue
        if key:
            seen_groups[key] = entry
        rendered_groups.append(entry)
    parts: list[dict] = []
    for group in rendered_groups:
        label_base = str(group.get("label") or "").strip()
        urls = group.get("urls") or []
        for index, url in enumerate(urls, 1):
            label = "دانلود"
            if label_base:
                label += f" {label_base}"
            if len(urls) > 1:
                label += f" ({index})"
            parts.append({"label": label[:120], "url": url})
    notes = par30_notes(full_text)
    body = append_notes_footer(description, notes["notes"])
    first_group = next((group for group in rendered_groups if group.get("label")), None)
    return {
        "title": title,
        "description": description,
        "body": body,
        "summary": clip(description.split("\n", 1)[0] if description else "", SUMMARY_MAX),
        "requirements_min_fields": min_fields,
        "requirements_recommended_fields": rec_fields,
        "requirements_min": format_requirements(min_fields),
        "requirements_recommended": format_requirements(rec_fields),
        "metadata": par30_metadata(root, full_text),
        "download_groups": rendered_groups,
        "download_parts": parts,
        "archive_password": notes["password"],
        "quick_notes": notes["notes"],
        "version": str(first_group.get("label") or "")[:40] if first_group else "",
        "url": base_url,
    }
