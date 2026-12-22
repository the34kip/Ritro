"""Steam's most-popular crawler across Iranian source sites (release 81).

The owner's ask: a button in the admin panel starts a crawler that takes Steam's
most-popular list (the same source lists ``app.services.steam_sync`` already reads),
searches the Iranian download sites for each game title (GameQ first — a plain list
``IRANIAN_SITES`` so more sites can be added later), and creates a draft listing for
every confident match with the source link, Steam genres as tags and the Steam
cover / banner / logo (the existing Steam import pipeline).

This module holds the pure pieces — site adapters, title scoring, the search that
takes an injectable ``fetch_page``, the settings / window rules and the scheduler
decision — so all of it is testable without a database or the network. The background
thread, the persisted on/off switch and the draft creation live in
``app.api.steam_crawler``.
"""
from __future__ import annotations

import difflib
import re
from urllib.parse import quote, unquote, urljoin, urlsplit

from app.services import steam_import

# One entry per Iranian source site. Adding a site = append an entry here and make sure
# its key has a parser in SEARCH_PARSERS (or the generic anchor parser handles it).
IRANIAN_SITES: list[dict] = [
    {
        "key": "gameq",
        "name": "GameQ",
        "base_url": "https://gameq.ir",
        "search_template": "https://gameq.ir/?s={query}",
    },
    {
        "key": "par30games",
        "name": "Par30Games",
        "base_url": "https://par30games.net",
        "search_template": "https://par30games.net/?s={query}",
    },
    {
        "key": "p30day",
        "name": "P30Day",
        "base_url": "https://p30day.com",
        "search_template": "https://p30day.com/?s={query}",
    },
]
SEARCH_SITE_KEYS = ("gameq", "par30games", "p30day")

# Which Steam lists make up "most popular", in order (most played first, then top sellers).
STEAM_SOURCE_KEYS = ("most_played", "top_sellers")

MATCH_THRESHOLD = 0.82
MAX_PER_RUN_DEFAULT = 25
MAX_PER_RUN_LIMIT = 200
DELAY_DEFAULT = 1.5
DELAY_MIN = 0.5
DELAY_MAX = 10.0
COOLDOWN_MINUTES = 60
# Release 100: the slow part of a crawl pass is the per-draft cover build (download the
# Steam art, cut a square, composite the logo, encode WebP) plus mirroring the banner and
# logo. Crawl runs skip it by default: the draft keeps the trusted remote Steam art URLs
# (or no image) and the cover can be built later from the panel. Set build_cover=True in
# run options to build the local cover during the crawl again.
BUILD_COVER_DEFAULT = False

SETTINGS_DEFAULTS = {
    "enabled": False,
    "window_start": "",
    "window_end": "",
    "max_per_run": MAX_PER_RUN_DEFAULT,
    "delay_seconds": DELAY_DEFAULT,
}

MESSAGE_WINDOW = "بازه زمانی باید هم ساعت شروع و هم ساعت پایان داشته باشد، مثل 02:00 و 06:00."
MESSAGE_WINDOW_FORMAT = "ساعت بازه زمانی باید به شکل HH:MM باشد، مثل 02:00."
MESSAGE_MAX_PER_RUN = f"سقف این اجرا باید بین ۱ تا {MAX_PER_RUN_LIMIT} باشد."
MESSAGE_DELAY = f"فاصله بین درخواست‌ها باید بین {DELAY_MIN} تا {DELAY_MAX} ثانیه باشد."
MESSAGE_NO_STEAM_LIST = "فهرست محبوب‌های استیم خوانده نشد؛ چند دقیقه بعد دوباره امتحان کن."
MESSAGE_NO_SITE_RESULT = "پستی از سایت‌های ایرانی پیدا نشد."

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def site_public() -> list[dict]:
    """The configured Iranian sites, for the panel to name them."""
    return [{"key": row["key"], "name": row["name"], "base_url": row["base_url"]}
            for row in IRANIAN_SITES]


def search_url_for(site: dict, title: str) -> str:
    return str(site.get("search_template") or "").format(query=quote(str(title or "").strip()))


def parse_gameq_search(raw: bytes, content_type: str = "", base_url: str = "") -> list[dict]:
    """Search-result posts on GameQ (WordPress ?s= page) reusing the GameQ list reader."""
    from app.services import link_import
    page = link_import.gameq_list_page(raw, content_type, base_url)
    return list(page.get("posts") or [])


# --- Par30Games (par30games.net, WordPress ?s= search) --------------------------------
_PAR30_HOSTS = {"par30games.net", "www.par30games.net"}
# Post URLs look like https://par30games.net/225236/download-counter-strike-2-steam-backup/
_PAR30_POST_RE = re.compile(r"^/(\d+)/([^/]+)/?$")
_PAR30_SKIP_PARTS = ("/category/", "/tag/", "/page/", "/author/", "/wp-", "/feed",
                     "/wp-content", "/wp-json", "/?s=", "/search", "/adv")
_PAR30_MAX_ITEMS = 60


def _host_of(url: str) -> str:
    from urllib.parse import urlsplit
    try:
        return (urlsplit(str(url or "").strip()).hostname or "").lower()
    except ValueError:
        return ""


def parse_par30games_search(raw: bytes, content_type: str = "", base_url: str = "") -> list[dict]:
    """Search-result posts on Par30Games (WordPress ?s= page).

    Every result anchor points at par30games.net/<numeric id>/<slug>/; navigation,
    category, tag, pagination and off-site links are skipped. The same post is usually
    linked twice (thumbnail and title), so the longest anchor text per URL wins.
    """
    from app.services import link_import
    parsed = link_import.parse_html(raw, content_type, base_url)
    by_url: dict[str, dict] = {}
    order: list[str] = []
    base = base_url or "https://par30games.net/"
    for anchor in parsed.get("anchors") or []:
        href = str(anchor.get("href") or "").strip()
        if not href:
            continue
        url = urljoin(base, href)
        if _host_of(url) not in _PAR30_HOSTS:
            continue
        parts = urlsplit(url)
        path = parts.path or "/"
        lower = path.lower()
        if any(part in lower for part in _PAR30_SKIP_PARTS):
            continue
        match = _PAR30_POST_RE.match(path)
        if not match:
            continue
        slug = match.group(2)
        if re.search(r"\.(jpg|jpeg|png|webp|gif|zip|rar|pdf|css|js)$", slug.lower()):
            continue
        clean_url = f"https://par30games.net/{match.group(1)}/{slug}/"
        title = " ".join(str(anchor.get("text") or "").split())[:120]
        if len(title) < 2:
            title = " ".join(unquote(slug).replace("-", " ").split())[:120]
        if not title:
            continue
        item = by_url.get(clean_url)
        if item is None:
            if len(order) >= _PAR30_MAX_ITEMS:
                continue
            item = {"url": clean_url, "title": title, "image": ""}
            by_url[clean_url] = item
            order.append(clean_url)
        elif len(title) > len(item["title"]):
            item["title"] = title
    return [by_url[key] for key in order]


# --- P30Day (p30day.com -> www.p30day.ir, WordPress ?s= search) -------------------------
_P30_HOSTS = {"p30day.com", "www.p30day.com", "p30day.ir", "www.p30day.ir"}
# Post URLs look like https://www.p30day.ir/euro-truck-simulator-2-93493.html (the slug
# may be percent-encoded Persian); category/blog roots (/game/..., /blog/...) are not posts.
_P30_POST_RE = re.compile(r"^/[^/]+-\d+\.html$", re.IGNORECASE)
_P30_SKIP_PARTS = ("/game/", "/tag/", "/page/", "/author/", "/feed", "/wp-", "/wp-content",
                   "/wp-json", "/search", "/blog/", "/ads", "/contact", "/donate", "/dmca")
_P30_MAX_ITEMS = 80


def parse_p30day_search(raw: bytes, content_type: str = "", base_url: str = "") -> list[dict]:
    """Search-result posts on P30Day (WordPress ?s= page, served from www.p30day.ir).

    Search results and sidebar/footer widgets all link to root-level <slug>-<id>.html
    articles; the title matcher picks the game, so every unique article link is returned
    (bounded) and duplicates keep the longest anchor text. URLs are canonicalised to the
    www.p30day.ir host that actually serves them.
    """
    from app.services import link_import
    parsed = link_import.parse_html(raw, content_type, base_url)
    by_url: dict[str, dict] = {}
    order: list[str] = []
    base = base_url or "https://www.p30day.ir/"
    for anchor in parsed.get("anchors") or []:
        href = str(anchor.get("href") or "").strip()
        if not href:
            continue
        url = urljoin(base, href)
        if _host_of(url) not in _P30_HOSTS:
            continue
        parts = urlsplit(url)
        path = parts.path or "/"
        lower = path.lower()
        if not _P30_POST_RE.match(path):
            continue
        if any(part in lower for part in _P30_SKIP_PARTS):
            continue
        clean_url = f"https://www.p30day.ir{path}"
        title = " ".join(str(anchor.get("text") or "").split())[:120]
        if len(title) < 2 or title in {"ادامه مطلب و دانلود", "بیشتر…", "بیشتر..."}:
            title = " ".join(unquote(path.rsplit("/", 1)[-1]).replace(".html", "").replace("-", " ").split())[:120]
        if not title:
            continue
        item = by_url.get(clean_url)
        if item is None:
            if len(order) >= _P30_MAX_ITEMS:
                continue
            item = {"url": clean_url, "title": title, "image": ""}
            by_url[clean_url] = item
            order.append(clean_url)
        elif len(title) > len(item["title"]):
            item["title"] = title
    return [by_url[key] for key in order]


SEARCH_PARSERS = {
    "gameq": parse_gameq_search,
    "par30games": parse_par30games_search,
    "p30day": parse_p30day_search,
}


def is_par30_url(url: str) -> bool:
    from app.services import link_import
    return link_import.is_par30_page(url)


def par30_page_info(url: str, *, fetch_page=None) -> dict:
    """Read one Par30Games game page (description, requirements, download groups).

    Never raises: an unreadable page comes back as ``{}`` so a crawl draft is still
    created from Steam's own data.
    """
    from app.services import link_import
    if fetch_page is None:
        fetch_page = link_import.fetch_page
    try:
        raw, content_type, final_url = fetch_page(url)
        post = link_import.read_par30_post(raw, content_type, final_url or url)
    except Exception:
        return {}
    return post if isinstance(post, dict) else {}


def external_gallery(banner: str = "", logo: str = "", screenshots=(),
                     *, limit: int = 6) -> list[str]:
    """Listing gallery from external image URLs only (banner, screenshots, logo)."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in [banner, *(screenshots or ()), logo]:
        url = str(raw or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        key = url.split("?", 1)[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(url)
        if len(out) >= max(1, int(limit or 6)):
            break
    return out


def parse_site_results(site: dict, raw: bytes, content_type: str = "", base_url: str = "") -> list[dict]:
    parser = SEARCH_PARSERS.get(str(site.get("key") or ""))
    if parser is None:
        return []
    return parser(raw, content_type, base_url)


# Extra words Iranian download sites put around a game's real title (release 100). Steam's
# own ``_title_query`` only strips a few English words, so «دانلود بازی X کامپیوتر + آپدیت
# v1.2» scored ~0.6 against «X» and never passed the 0.82 threshold. These are only
# stripped from the site title before comparing; a version token like v1.62.4.2 is dropped
# whole. Digits (so «Counter-Strike 2» keeps its 2) are never in this set.
_SITE_NOISE = frozenset({
    "دانلود", "بازی", "بک", "بکاپ", "بکآپ", "آپ", "برای", "کامپیوتر", "کامیپوتر",
    "نسخه", "آپدیت", "کرک", "شده", "فارسی", "ساز", "فارسیساز", "دوبله", "رایگان",
    "جدید", "جدیدترین", "کامل", "اورجینال", "پورتابل", "کمپرس", "فقط", "لینک",
    "مستقیم", "حجم", "به", "با", "از", "در", "را", "و", "های", "این", "آن",
    "pc", "windows", "win", "game", "games", "download", "full", "version", "free",
    "repack", "update", "updated", "edition", "deluxe", "goty", "complete", "final",
    "the", "and", "of", "for", "with",
})
_VERSION_TOKEN_RE = re.compile(r"\bv(?:er(?:sion)?)?\s*\d+(?:[.\-_]\d+)*[a-z0-9]*\b",
                               re.IGNORECASE)


def _site_clean(value) -> str:
    """Normalised site title with the site's own wrapper words and version tokens gone."""
    text = _VERSION_TOKEN_RE.sub(" ", str(value or ""))
    normalized = steam_import.normalize_title(text)
    words = [word for word in normalized.split() if word not in _SITE_NOISE]
    cleaned = " ".join(words).strip()
    return cleaned or normalized


def _contains_phrase(haystack: str, needle: str) -> bool:
    needle = str(needle or "").strip()
    if len(needle) < 3 or not haystack:
        return False
    pattern = r"(?<![0-9a-z])" + re.escape(needle) + r"(?![0-9a-z])"
    return re.search(pattern, haystack) is not None


def title_score(steam_title: str, candidate: str) -> float:
    """Similarity 0..1 between a Steam game name and a site post title.

    Compares the cleaned titles (Steam's ``normalize_title``), the noise-stripped forms
    (so «دانلود بازی Counter Strike 2» matches «Counter-Strike 2») and the site-cleaned
    form, and treats the Steam title appearing as a whole phrase inside a longer site
    title («دانلود بک آپ بازی Counter-Strike 2 برای PC») as a near-perfect match.
    """
    raw_a = steam_import.normalize_title(steam_title)
    raw_b = steam_import.normalize_title(candidate)
    if not raw_a or not raw_b:
        return 0.0
    if raw_a == raw_b:
        return 1.0
    try:
        clean_a = steam_import._title_query(steam_title)  # noqa: SLF001 (same project helper)
    except Exception:
        clean_a = raw_a
    clean_b = _site_clean(candidate)
    if clean_a and clean_b and clean_a == clean_b:
        return 1.0
    best = 0.0
    for left, right in ((raw_a, raw_b), (clean_a, clean_b)):
        if not left or not right:
            continue
        if left == right:
            return 1.0
        ratio = difflib.SequenceMatcher(None, left, right).ratio()
        best = max(best, ratio)
    if (_contains_phrase(raw_b, raw_a) or _contains_phrase(raw_b, clean_a)
            or _contains_phrase(clean_b, clean_a) or _contains_phrase(clean_b, raw_a)):
        best = max(best, 0.97)
    return round(min(1.0, best), 3)


# --- Duplicate listing check (release 100) -------------------------------------------
# A crawl pass must never add a game the site already has, whatever route it came from.
# The index keeps every existing listing's Steam App ID, normalised title and normalised
# site URLs (source page plus every download part), pending drafts included.

def normalize_site_url(url) -> str:
    """Host + path of a site URL, lower-cased, without www/scheme/query/fragment/slash."""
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
    return f"{host}{path}".lower()


def _title_keys(title) -> set[str]:
    keys: set[str] = set()
    raw = steam_import.normalize_title(title)
    if raw:
        keys.add(raw)
    try:
        clean = steam_import._title_query(title)  # noqa: SLF001
    except Exception:
        clean = raw
    if clean and len(clean) >= 3:
        keys.add(clean)
    return keys


def build_dedupe_index(rows) -> dict:
    """Build the duplicate index from dicts ``{steam_appid, title, urls}``."""
    index: dict = {"appids": set(), "titles": set(), "urls": set()}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        appid = row.get("steam_appid")
        if appid:
            try:
                index["appids"].add(int(appid))
            except (TypeError, ValueError):
                pass
        for key in _title_keys(row.get("title") or ""):
            index["titles"].add(key)
        urls = list(row.get("urls") or [])
        if row.get("source_site_url"):
            urls.append(row.get("source_site_url"))
        for raw_url in urls:
            norm = normalize_site_url(raw_url)
            if norm:
                index["urls"].add(norm)
    return index


def add_to_dedupe_index(index: dict, *, appid=0, title="", urls=()) -> dict:
    if not isinstance(index, dict):
        index = {"appids": set(), "titles": set(), "urls": set()}
    if appid:
        try:
            index["appids"].add(int(appid))
        except (TypeError, ValueError):
            pass
    for key in _title_keys(title):
        index["titles"].add(key)
    for raw_url in urls or []:
        norm = normalize_site_url(raw_url)
        if norm:
            index["urls"].add(norm)
    return index


def duplicate_reason(index: dict, *, appid=0, title="", url="") -> str:
    """``"appid"`` / ``"title"`` / ``"url"`` when this listing already exists, else ``"\"``."""
    if not isinstance(index, dict):
        return ""
    if appid:
        try:
            if int(appid) in (index.get("appids") or set()):
                return "appid"
        except (TypeError, ValueError):
            pass
    title_keys = _title_keys(title)
    if title_keys and title_keys & (index.get("titles") or set()):
        return "title"
    norm = normalize_site_url(url)
    if norm and norm in (index.get("urls") or set()):
        return "url"
    return ""


def squeeze_steam_list(lists: dict) -> list[int]:
    """Steam's most-popular App IDs in order (most played, then top sellers), deduplicated."""
    out: list[int] = []
    seen: set[int] = set()
    for key in STEAM_SOURCE_KEYS:
        for raw in (lists or {}).get(key) or []:
            try:
                appid = int(raw)
            except (TypeError, ValueError):
                continue
            if appid <= 0 or appid in seen:
                continue
            seen.add(appid)
            out.append(appid)
    return out


# Short alias used by tests and the worker.
steam_popular_appids = squeeze_steam_list


def search_iranian_sites(title: str, *, sites=None, fetch_page=None, threshold: float = MATCH_THRESHOLD) -> dict:
    """Search each configured site for one game title; returns the best match and status.

    ``fetch_page(url) -> (raw, content_type, final_url)`` is injectable; the default is
    the project's own ``link_import.fetch_page``. Never raises: site failures come back
    in ``errors`` and the other sites still get searched.
    """
    if fetch_page is None:
        from app.services import link_import
        fetch_page = link_import.fetch_page
    site_list = list(IRANIAN_SITES if sites is None else sites)
    best: dict | None = None
    reports: list[dict] = []
    errors: list[str] = []
    for site in site_list:
        name = str(site.get("name") or site.get("key") or "سایت")
        report = {"key": site.get("key", ""), "name": name, "ok": False, "count": 0, "error": ""}
        try:
            url = search_url_for(site, title)
            raw, content_type, final_url = fetch_page(url)
            posts = parse_site_results(site, raw, content_type, final_url or url)
        except Exception as exc:
            message = getattr(exc, "message", "") or f"{type(exc).__name__}"
            report["error"] = message
            errors.append(f"{name}: {message}")
            reports.append(report)
            continue
        report["ok"] = True
        report["count"] = len(posts)
        reports.append(report)
        for post in posts:
            post_url = str(post.get("url") or "").strip()
            post_title = str(post.get("title") or "").strip()
            if not post_url:
                continue
            score = title_score(title, post_title)
            if score < threshold:
                continue
            candidate = {
                "site_key": str(site.get("key") or ""),
                "site_name": name,
                "site_base": str(site.get("base_url") or ""),
                "url": post_url,
                "title": post_title or title,
                "score": score,
            }
            if best is None or score > best["score"]:
                best = candidate
    return {"match": best, "sites": reports, "errors": errors, "threshold": threshold}


def find_match(title: str, *, sites=None, fetch_page=None, threshold: float = MATCH_THRESHOLD) -> dict | None:
    return search_iranian_sites(title, sites=sites, fetch_page=fetch_page, threshold=threshold).get("match")


def normalize_settings(data, current: dict | None = None) -> dict:
    """Validate a settings patch; returns the full settings object (Persian errors)."""
    if hasattr(data, "model_dump"):
        data = data.model_dump(exclude_unset=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("تنظیمات کراولر باید یک شیء باشد.")
    merged = dict(SETTINGS_DEFAULTS)
    if isinstance(current, dict):
        for key in SETTINGS_DEFAULTS:
            if key in current and current[key] is not None:
                merged[key] = current[key]
    for key in SETTINGS_DEFAULTS:
        if key in data and data[key] is not None:
            merged[key] = data[key]
    enabled = merged.get("enabled")
    if not isinstance(enabled, bool):
        enabled = str(enabled).strip().lower() in {"1", "true", "on", "yes"}
    window_start = str(merged.get("window_start") or "").strip()
    window_end = str(merged.get("window_end") or "").strip()
    if bool(window_start) != bool(window_end):
        raise ValueError(MESSAGE_WINDOW)
    for value in (window_start, window_end):
        if value and not _HHMM_RE.match(value):
            raise ValueError(MESSAGE_WINDOW_FORMAT)
    try:
        max_per_run = int(merged.get("max_per_run"))
    except (TypeError, ValueError):
        raise ValueError(MESSAGE_MAX_PER_RUN) from None
    if max_per_run < 1 or max_per_run > MAX_PER_RUN_LIMIT:
        raise ValueError(MESSAGE_MAX_PER_RUN)
    try:
        delay = float(merged.get("delay_seconds"))
    except (TypeError, ValueError):
        raise ValueError(MESSAGE_DELAY) from None
    if delay < DELAY_MIN or delay > DELAY_MAX:
        raise ValueError(MESSAGE_DELAY)
    return {
        "enabled": bool(enabled),
        "window_start": window_start,
        "window_end": window_end,
        "max_per_run": max_per_run,
        "delay_seconds": round(delay, 2),
    }


def window_allows(hhmm: str, window_start: str, window_end: str) -> bool:
    """Whether HH:MM falls inside the optional daily window (overnight windows included)."""
    start = str(window_start or "").strip()
    end = str(window_end or "").strip()
    if not start or not end:
        return True
    now = str(hhmm or "").strip()
    if not _HHMM_RE.match(now):
        return False
    if start <= end:
        return start <= now < end
    # Overnight window, e.g. 22:00 -> 06:00.
    return now >= start or now < end


def scheduler_decision(*, enabled: bool, running: bool, in_window: bool,
                       cooldown_ready: bool = True) -> str:
    """What the scheduler should do on this tick: ``start``, ``stop`` or ``idle``.

    The crawler is never left running 24/7: disabled stops a live pass, outside the
    owner's window stops a live pass, and a new pass starts only when enabled, inside
    the window, after the cooldown and while nothing is already running.
    """
    if not enabled:
        return "stop" if running else "idle"
    if running:
        return "idle" if in_window else "stop"
    if in_window and cooldown_ready:
        return "start"
    return "idle"


__all__ = [
    "BUILD_COVER_DEFAULT", "COOLDOWN_MINUTES", "DELAY_DEFAULT", "IRANIAN_SITES",
    "MATCH_THRESHOLD", "MAX_PER_RUN_DEFAULT", "MAX_PER_RUN_LIMIT", "MESSAGE_NO_SITE_RESULT",
    "MESSAGE_NO_STEAM_LIST", "SEARCH_PARSERS", "SEARCH_SITE_KEYS", "SETTINGS_DEFAULTS",
    "STEAM_SOURCE_KEYS", "add_to_dedupe_index", "build_dedupe_index", "duplicate_reason",
    "find_match", "external_gallery", "is_par30_url", "normalize_settings",
    "normalize_site_url", "par30_page_info", "parse_gameq_search",
    "parse_p30day_search", "parse_par30games_search", "parse_site_results",
    "scheduler_decision", "search_iranian_sites", "search_url_for", "site_public",
    "squeeze_steam_list", "steam_popular_appids", "title_score", "window_allows",
]


def extract_download_links(raw, content_type: str = "", base_url: str = "", *, limit: int = 5) -> list[dict]:
    """Live-checked download parts from a matched post page (generic adapter)."""
    from urllib.parse import urljoin, urlsplit
    from app.services import link_import, link_check
    text = link_import.decode_html(raw or b"", content_type or "")
    parsed = link_import.parse_html(raw or b"", content_type or "", base_url or "")
    cands: list[tuple[str, str]] = []
    for anchor in parsed.get("anchors") or []:
        href = str(anchor.get("href") or "").strip()
        if href:
            cands.append((urljoin(base_url or "", href), str(anchor.get("text") or "")))
    import re as _re
    for m in _re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', text or "", _re.I | _re.S):
        label = _re.sub(r"<[^>]+>", " ", m.group(2))
        cands.append((urljoin(base_url or "", m.group(1)), " ".join(label.split())[:80]))
    host0 = (urlsplit(base_url or "").hostname or "").lower().replace("www.", "")
    scored, seen = [], set()
    for full, label in cands:
        low = full.lower()
        if not low.startswith(("http://", "https://")) or low.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".css", ".js", ".svg", ".mp4")):
            continue
        if any(x in low for x in ("wp-login", "add-to-cart", "wp-json", "/feed", "instagram.com", "facebook.com", "twitter.com", "t.me/share", "youtube.com", "aparat.com", "google.com")):
            continue
        if normalize_site_url(full) == normalize_site_url(base_url or ""):
            continue
        h = (urlsplit(full).hostname or "").lower()
        score = 0
        if any(d in h for d in ("drive.google", "mediafire", "mega.nz", "dropbox", "dl.", "download", "cdn", "s3.", "storage", "upload", "file", "pgupgame", "dlget", "dlhas", "mehrfile", "archive.org", "daramet", "pirategames", "farsroid", "soft98")):
            score += 5
        if any(low.split("?")[0].endswith(e) for e in (".zip", ".rar", ".7z", ".apk", ".iso", ".part", ".bin")):
            score += 4
        if _re.search(r"(دانلود|Download|\bDL\b|پارت|قسمت|Direct)", label or "", _re.I):
            score += 3
        if _re.search(r"(/download|/dl/|/dl\.|\?dl=|/get/|/file/|/go/|/redirect|/f/|/downloads/)", (urlsplit(full).path or "").lower()):
            score += 3
        if h == host0 and score < 3:
            score = 0
        if score <= 0:
            continue
        key = normalize_site_url(full)
        if key in seen:
            continue
        seen.add(key)
        scored.append((score, full, label))
    scored.sort(key=lambda x: -x[0])
    parts: list[dict] = []
    for _score, full, label in scored[:14]:
        res = link_check.probe_link(full) if hasattr(link_check, "probe_link") else {"ok": False}
        if not res.get("ok"):
            continue
        parts.append({"label": (label or "دانلود مستقیم")[:54], "url": full})
        if len(parts) >= max(1, int(limit or 5)):
            break
    return parts


def page_info(url: str, site_key: str = "", *, fetch_page=None) -> dict:
    """Read one matched post page (Par30 / GameQ / P30Day / generic): description + live parts.

    Never raises: an unreadable page comes back as ``{}``.
    """
    from app.services import link_import
    if fetch_page is None:
        fetch_page = link_import.fetch_page
    try:
        raw, content_type, final_url = fetch_page(url)
    except Exception:
        return {}
    final_url = final_url or url
    if not raw:
        return {}
    post: dict = {}
    try:
        if is_par30_url(url):
            post = link_import.read_par30_post(raw, content_type, final_url)
    except Exception:
        post = {}
    if not post:
        try:
            key = str(site_key or "")
            if key == "gameq":
                g = link_import.read_gameq_post(raw, content_type, final_url)
                post = {"title": g.get("title") or "", "description": g.get("description") or g.get("summary") or "",
                        "body": g.get("body") or "", "tags": g.get("tags") or []}
            else:
                parsed = link_import.parse_html(raw, content_type, final_url)
                post = {"title": parsed.get("title") or "", "description": parsed.get("description") or parsed.get("summary") or "",
                        "body": parsed.get("body") or parsed.get("description") or "", "tags": parsed.get("tags") or []}
        except Exception:
            post = {}
    if not post:
        return {}
    if not post.get("download_parts"):
        try:
            post["download_parts"] = extract_download_links(raw, content_type, final_url)
        except Exception:
            post["download_parts"] = []
    return post

