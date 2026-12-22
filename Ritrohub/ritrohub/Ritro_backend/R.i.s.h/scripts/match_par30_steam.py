#!/usr/bin/env python3
"""Map Par30Games post titles to Steam App IDs (release 108 helper).

Walks the Par30Games listing pages (default ``https://par30games.net/pc/compact/`` plus
``/page/N/`` when ``--pages`` is given), pulls the game title out of each post title
(«دانلود بازی X برای کامپیوتر» -> «X»), searches Steam's public store search API
(``/api/storesearch/?term=...&l=english&cc=us``), scores every candidate by normalised
token overlap + difflib fuzzy ratio, keeps matches scoring >= 85 (default) that also
share a real token, and verifies each hit with ``/api/appdetails`` (confirmed name and
screenshot count). Writes the result as JSON:

    {
      "generated_at": "...",
      "sources": ["https://par30games.net/pc/compact/", ...],
      "threshold": 85,
      "count": 12,
      "matches": [
        {"title": "Hollow Knight", "url": "https://par30games.net/8701/.../",
         "appid": 367520, "steam_name": "Hollow Knight", "score": 100, "shots": 7}
      ],
      "unmatched": [{"title": "...", "url": "...", "best_score": 61}]
    }

Usage:
    python scripts/match_par30_steam.py
    python scripts/match_par30_steam.py --limit 40 --pages 2 --out data/par30_steam_map.json
    python scripts/match_par30_steam.py --threshold 90 --no-details --delay 0.5

Stdlib only: urllib for HTTP and html.parser for the listing page. ``requests`` and
``bs4`` are used when they happen to be installed, otherwise the stdlib path runs.
Nothing here needs the database, a Steam API key or the app config; only the public
Steam endpoints and the public Par30Games pages are read.
"""
from __future__ import annotations

import argparse
import difflib
import html as html_lib
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_URL = "https://par30games.net/pc/compact/"
STEAM_SEARCH_URL = "https://store.steampowered.com/api/storesearch/"
STEAM_DETAILS_URL = "https://store.steampowered.com/api/appdetails"
DEFAULT_OUT = "data/par30_steam_map.json"
DEFAULT_THRESHOLD = 85

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "fa-IR,fa;q=0.9,en-US;q=0.8,en;q=0.7",
}

_PAR30_HOSTS = {"par30games.net", "www.par30games.net"}
_PAR30_POST_RE = re.compile(r"^/(\d+)/([^/]+)/?$")
_PAR30_SKIP_PARTS = ("/category/", "/tag/", "/page/", "/author/", "/wp-", "/feed",
                     "/wp-content", "/wp-json", "/search", "/ads", "/contact",
                     "/donate", "/dmca", "/topics/", "/edu/", "/adv/", "/pc/compact")

# --- title normalisation -----------------------------------------------------------------

_FA_DIGITS = str.maketrans({
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
})

# Words the site wraps around the game name. Stripped only from the edges, so a game
# actually called «بازی ...» or «PC Building Simulator» keeps its words.
_LEADING_NOISE = {
    "دانلود", "بازی", "بکاپ", "بک", "آپ", "آپدیت", "کرک", "نسخه", "فارسی",
    "فارسیساز", "رایگان", "جدید", "جدیدترین", "کامل", "اورجینال", "دوبله",
    "کمحجم", "کم", "حجم", "مستقیم", "لینک", "بکآپ", "تک", "آخرین", "به", "با",
    "و", "از",
}
_TRAILING_NOISE = {
    "برای", "مخصوص", "کامپیوتر", "کامیپوتر", "کمپیوتر", "pc", "windows", "win",
    "ویندوز", "فارسی", "فارسیساز", "فارسیساز", "دوبله", "رایگان", "کرک",
    "شده", "کامل", "اورجینال", "کم", "حجم", "جدید", "جدیدترین", "نسخه",
    "نهایی", "آپدیت", "آپدیتشده", "download", "repack", "cracked", "update", "updated",
}
# Extra words an edition name may add without making it a different game.
_EDITION_NOISE = {
    "the", "a", "an", "of", "and", "for", "with", "edition", "deluxe", "definitive",
    "goty", "complete", "final", "remastered", "remaster", "anniversary", "classic",
    "ultimate", "gold", "enhanced", "hd", "collection", "steam", "full", "free",
    "download", "update", "updated", "repack", "cracked", "نسخه", "کامل",
    "ویژه", "نهایی", "اورجینال", "استیم",
}
_STOPWORDS = {"the", "a", "an", "of", "and", "for", "with", "to", "in", "on", "vs",
              "versus"}

_VERSION_RE = re.compile(
    r"(?:\bv(?:er(?:sion)?)?\.?\s*\d+(?:[.\-_]\d+)*[a-z0-9]*\b"
    r"|\bآپدیت\s*\d+(?:[.\-_]\d+)*\b"
    r"|\bنسخه\s*\d+(?:[.\-_]\d+)*\b)", re.IGNORECASE)
_PAREN_RE = re.compile(r"[\(\[\{（][^)\]\}）]*[\)\]\}）]")
_CAMEL_RE = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[a-z0-9])(?=[A-Z][a-z])")
_PUNCT_RE = re.compile(r"[^\w\s]+", re.UNICODE)
_WS_RE = re.compile(r"\s+")


def normalize_digits(text) -> str:
    """Map Persian/Arabic digits to ASCII and unify Persian glyph variants."""
    value = str(text or "").translate(_FA_DIGITS)
    value = value.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
    value = value.replace("\u200c", " ").replace("\u200f", " ").replace("\u200e", " ")
    value = unicodedata.normalize("NFC", value)
    return value


def normalize_title(text) -> str:
    """Lowercase, punctuation-free, camelCase-split comparison form of a title."""
    value = normalize_digits(text)
    value = _CAMEL_RE.sub(" ", value)
    value = value.lower()
    value = _PUNCT_RE.sub(" ", value)
    return _WS_RE.sub(" ", value).strip()


def extract_game_title(title) -> str:
    """Pull the game name out of a Par30Games post title.

    «دانلود بازی Rayman Legends Retold برای کامپیوتر» -> «Rayman Legends Retold»
    «دانلود بک آپ بازی Counter-Strike 2 برای PC» -> «Counter-Strike 2»
    """
    raw = str(title or "")
    value = normalize_digits(raw)
    value = value.replace("بک آپ", "بکاپ").replace("بک‌آپ", "بکاپ")
    # Parenthetical extras such as «(آپدیت 1.2)» are never the game name.
    value = _PAREN_RE.sub(" ", value)
    # «... + آپدیت/DLC» — keep what comes before the first plus.
    if "+" in value:
        value = value.split("+", 1)[0]
    value = _VERSION_RE.sub(" ", value)
    value = value.replace(":", " : ").replace("：", " : ").strip()

    tokens = value.split()
    changed = True
    while changed and tokens:
        changed = False
        while tokens and normalize_title(tokens[0]) in _LEADING_NOISE:
            tokens.pop(0)
            changed = True
        while tokens and (normalize_title(tokens[-1]) in _TRAILING_NOISE
                          or tokens[-1].strip(" :–—-") == ""
                          or tokens[-1] in {"برای", "مخصوص"}):
            tokens.pop()
            changed = True
    cleaned = " ".join(tokens).strip(" :–—-\"'«»")
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    return cleaned or _WS_RE.sub(" ", normalize_digits(raw)).strip()


def _tokens(normalized: str) -> set[str]:
    return {tok for tok in normalized.split() if tok}


def _content_tokens(normalized: str) -> set[str]:
    return {tok for tok in normalized.split() if tok and tok not in _STOPWORDS}


def _contains_phrase(haystack: str, needle: str) -> bool:
    needle = str(needle or "").strip()
    if len(needle) < 3 or not haystack:
        return False
    pattern = r"(?<![0-9a-z])" + re.escape(needle) + r"(?![0-9a-z])"
    return re.search(pattern, haystack) is not None


def has_token_match(site_title: str, steam_name: str) -> bool:
    """True when the two names share at least one real token (a word of 3+ chars or a number)."""
    ta = _content_tokens(normalize_title(extract_game_title(site_title)))
    tb = _content_tokens(normalize_title(steam_name))
    for tok in ta & tb:
        if len(tok) >= 3 or tok.isdigit():
            return True
    return False


def score_match(site_title: str, steam_name: str) -> int:
    """0..100 similarity between a Par30Games post title and a Steam game name.

    Exact normalised names score 100; the same tokens (or an edition-word difference)
    score 98/95; otherwise a 60/40 blend of token Dice overlap and difflib ratio.
    """
    a = normalize_title(extract_game_title(site_title))
    b = normalize_title(steam_name)
    if not a or not b:
        return 0
    if a == b:
        return 100
    ta = _content_tokens(a)
    tb = _content_tokens(b)
    if ta and ta == tb:
        return 98
    if ta and tb:
        extra = (ta - tb) | (tb - ta)
        if extra and extra <= _EDITION_NOISE:
            # One side is the other plus edition/noise words, e.g. «X Definitive Edition».
            smaller = ta if ta <= tb else tb
            if smaller:
                return 95
    shared = ta & tb
    if not shared:
        return 0
    dice = 200.0 * len(shared) / (len(ta) + len(tb))
    ratio = 100.0 * difflib.SequenceMatcher(None, a, b).ratio()
    # A whole Steam name appearing as a phrase inside the site title nudges it up, but not
    # past a true match; the same phrase inside a longer Steam name gets no bonus.
    if len(b) >= 3 and _contains_phrase(a, b):
        ratio = max(ratio, 90.0)
    blended = 0.6 * dice + 0.4 * ratio
    return int(round(max(0.0, min(94.0, blended))))


def pick_best(site_title: str, candidates, threshold: int = DEFAULT_THRESHOLD) -> dict | None:
    """Best Steam candidate for a Par30Games title, or None below the threshold.

    ``candidates`` is the ``items`` list of Steam's storesearch JSON (each with ``id``,
    ``name`` and ``type``). Requires score >= threshold and a shared real token.
    """
    best = None
    for item in candidates or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or "app").lower()
        if kind not in ("app", "game"):
            continue
        name = str(item.get("name") or "").strip()
        low_name = normalize_title(name)
        if any(bad in low_name.split() for bad in ("soundtrack", "ost")):
            continue
        try:
            appid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        if not name or appid <= 0:
            continue
        score = score_match(site_title, name)
        if score < threshold or not has_token_match(site_title, name):
            continue
        row = {"appid": appid, "steam_name": name, "score": score}
        if best is None or row["score"] > best["score"]:
            best = row
        elif row["score"] == best["score"] and len(name) < len(best["steam_name"]):
            # Equal score: the tighter name («X» over «X Demo Edition») wins.
            best = row
    return best


# --- HTML parsing (pure) -----------------------------------------------------------------

class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors: list[dict] = []
        self._cur: dict | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if str(tag).lower() == "a":
            attr = {str(k).lower(): (v or "") for k, v in attrs}
            self._cur = {"href": attr.get("href", ""), "title": attr.get("title", "")}
            self._buf = []

    def handle_data(self, data):
        if self._cur is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if str(tag).lower() == "a" and self._cur is not None:
            text = " ".join("".join(self._buf).split())
            self._cur["text"] = text
            self.anchors.append(self._cur)
            self._cur = None
            self._buf = []


def _anchors_from_html(raw: str) -> list[dict]:
    """All anchors on the page as {href, text, title}. Uses bs4 when installed."""
    try:
        from bs4 import BeautifulSoup  # type: ignore
    except Exception:
        parser = _AnchorParser()
        parser.feed(raw)
        parser.close()
        return parser.anchors
    soup = BeautifulSoup(raw, "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        out.append({
            "href": a.get("href") or "",
            "text": " ".join(a.get_text(" ", strip=True).split()),
            "title": a.get("title") or "",
        })
    return out


def parse_post_links(raw, base_url: str = "https://par30games.net/") -> list[dict]:
    """Post links + titles from a Par30Games listing page, in page order, deduped."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
    by_url: dict[str, dict] = {}
    order: list[str] = []
    for anchor in _anchors_from_html(text):
        href = str(anchor.get("href") or "").strip()
        if not href or href.startswith("#") or href.startswith("mailto:"):
            continue
        url = urljoin(base_url, href)
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if host not in _PAR30_HOSTS:
            continue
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
        title = " ".join(str(anchor.get("text") or "").split())
        if len(title) < 2:
            title = " ".join(str(anchor.get("title") or "").split())
        if len(title) < 2:
            title = " ".join(html_lib.unescape(unquote(slug)).replace("-", " ").split())
        title = title[:160]
        if not title:
            continue
        item = by_url.get(clean_url)
        if item is None:
            item = {"title": title, "url": clean_url}
            by_url[clean_url] = item
            order.append(clean_url)
        elif len(title) > len(item["title"]):
            item["title"] = title
    return [by_url[key] for key in order]


# --- network -----------------------------------------------------------------------------

def http_get(url: str, params: dict | None = None, timeout: int = 20) -> bytes:
    """GET a URL and return the body bytes. requests when installed, else urllib."""
    if params:
        sep = "&" if "?" in url else "?"
        url = url + sep + "&".join(f"{quote(str(k))}={quote(str(v))}" for k, v in params.items())
    try:
        import requests  # type: ignore
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        return resp.content
    except ImportError:
        pass
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 (public http/https URLs only)
        return resp.read()


def _get_json(url: str, params: dict | None = None, retries: int = 2) -> dict | list | None:
    for attempt in range(retries + 1):
        try:
            body = http_get(url, params=params)
            return json.loads(body.decode("utf-8", "replace"))
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            if attempt >= retries:
                print(f"  ! {url} failed: {exc}", file=sys.stderr)
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def steam_search(term: str) -> list[dict]:
    data = _get_json(STEAM_SEARCH_URL, {"term": term, "l": "english", "cc": "us"})
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return data["items"]
    return []


def steam_details(appid: int) -> dict | None:
    """Verified {name, shots} from appdetails, or None when the call failed/unsuccessful."""
    data = _get_json(STEAM_DETAILS_URL, {"appids": appid, "l": "english", "cc": "us"}, retries=1)
    if not isinstance(data, dict):
        return None
    entry = data.get(str(appid))
    if not isinstance(entry, dict) or not entry.get("success"):
        return None
    info = entry.get("data") or {}
    shots = info.get("screenshots") or []
    return {
        "name": str(info.get("name") or "").strip(),
        "shots": len(shots) if isinstance(shots, list) else 0,
    }


def page_url(base: str, page: int) -> str:
    base = base.rstrip("/") + "/"
    if page <= 1:
        return base
    return f"{base}page/{page}/"


# --- main --------------------------------------------------------------------------------

def run(urls: list[str], *, pages: int = 1, limit: int = 60, threshold: int = DEFAULT_THRESHOLD,
        out_path: Path | None = None, delay: float = 1.0, details: bool = True,
        fetch=steam_search, details_fetch=steam_details, get=http_get) -> dict:
    """Crawl listings, match against Steam, write JSON and return the payload."""
    sources: list[str] = []
    posts: list[dict] = []
    seen_urls: set[str] = set()
    for base in urls:
        for page in range(1, max(1, pages) + 1):
            target = page_url(base, page)
            if page > 1 and target in sources:
                continue
            try:
                raw = get(target)
            except (HTTPError, URLError, TimeoutError, OSError) as exc:
                print(f"  ! page {target} failed: {exc}", file=sys.stderr)
                break
            sources.append(target)
            found = parse_post_links(raw, target)
            print(f"  {target}: {len(found)} posts")
            if not found:
                break
            for post in found:
                if post["url"] in seen_urls:
                    continue
                seen_urls.add(post["url"])
                posts.append(post)
                if limit and len(posts) >= limit:
                    break
            if limit and len(posts) >= limit:
                break
            if delay > 0:
                time.sleep(delay)
        if limit and len(posts) >= limit:
            break

    matches: list[dict] = []
    unmatched: list[dict] = []
    for index, post in enumerate(posts, 1):
        clean_title = extract_game_title(post["title"])
        if not clean_title or len(clean_title) < 2:
            unmatched.append({"title": clean_title or post["title"], "url": post["url"],
                              "best_score": 0})
            continue
        candidates = fetch(clean_title)
        best = pick_best(clean_title, candidates, threshold)
        if delay > 0:
            time.sleep(delay)
        if not best:
            best_score = 0
            for item in candidates or []:
                if isinstance(item, dict) and item.get("name"):
                    best_score = max(best_score, score_match(clean_title, item["name"]))
            unmatched.append({"title": clean_title, "url": post["url"],
                              "best_score": best_score})
            print(f"  [{index}/{len(posts)}] - {clean_title} (best {best_score})")
            continue
        steam_name = best["steam_name"]
        shots = None
        if details:
            info = details_fetch(best["appid"])
            if delay > 0:
                time.sleep(delay)
            if info is None:
                # The appdetails check could not confirm this app id — leave it out.
                unmatched.append({"title": clean_title, "url": post["url"],
                                  "best_score": best["score"]})
                print(f"  [{index}/{len(posts)}] ? {clean_title} -> {best['appid']} "
                      "(appdetails failed)")
                continue
            steam_name = info.get("name") or steam_name
            shots = info.get("shots")
        row = {
            "title": clean_title,
            "url": post["url"],
            "appid": best["appid"],
            "steam_name": steam_name,
            "score": best["score"],
            "shots": shots,
        }
        matches.append(row)
        print(f"  [{index}/{len(posts)}] + {clean_title} -> {best['appid']} "
              f"{steam_name} ({best['score']})")

    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": sources,
        "threshold": threshold,
        "count": len(matches),
        "matches": matches,
        "unmatched": unmatched,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Match Par30Games post titles to Steam App IDs and write a JSON map")
    parser.add_argument("--url", action="append", default=None,
                        help=f"listing page to crawl (repeatable; default {DEFAULT_URL})")
    parser.add_argument("--pages", type=int, default=1,
                        help="pages of /page/N/ to walk per listing page (default 1)")
    parser.add_argument("--limit", type=int, default=60,
                        help="max posts to look up (default 60; 0 = no limit)")
    parser.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                        help=f"minimum match score 0-100 (default {DEFAULT_THRESHOLD})")
    parser.add_argument("--out", default=DEFAULT_OUT,
                        help=f"output JSON path (default {DEFAULT_OUT})")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="seconds between requests (default 1.0)")
    parser.add_argument("--no-details", action="store_true",
                        help="skip the appdetails verification call (shots stays null)")
    args = parser.parse_args(argv)

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    urls = args.url or [DEFAULT_URL]
    payload = run(
        urls,
        pages=args.pages,
        limit=args.limit,
        threshold=args.threshold,
        out_path=out,
        delay=max(0.0, args.delay),
        details=not args.no_details,
    )
    print(f"wrote {out} — {payload['count']} matches from {len(payload['sources'])} pages "
          f"({len(payload['unmatched'])} unmatched)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
