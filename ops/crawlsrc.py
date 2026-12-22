"""Crawl active web sources for فارسی‌ساز / mod listings with live download links.

v2 (weekly crawler, 23 Dec 2026): plain source, bug fixes:
- charset-aware HTML decode + mojibake repair for Persian text
- AppID from Steam links / Par30 map first, then verified Steam title match
- digit-leading game titles (007 ...) produce Steam queries
- anchors from link_import.parse_html (dicts) and regex (tuples) both handled
- title/AppID/URL dedupe (kind aware) + optional update of existing listings
- real download-link extraction per site adapter with live check; no source-page fallback
- dry_run mode: discovers/matches/verifies without writing

ARG (JSON via OPS_ARG_B64):
  {"mode":"run","ids":[27,28],"max_per_source":8,"publish":true,"budget":1800}
  {"mode":"run","dry_run":true,"ids":[27],"max_per_source":5}
"""
import sys, os, json, base64, zlib, re, socket, time, ssl, unicodedata, html as html_lib
import urllib.request, urllib.error, urllib.parse
import concurrent.futures as cf

sys.path.insert(0, "/app")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CTX = ssl._create_unverified_context()
OPENER = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))
socket.setdefaulttimeout(12)

ARGS = {}
if os.environ.get("OPS_ARG_B64"):
    try:
        ARGS = json.loads(base64.b64decode(os.environ["OPS_ARG_B64"]).decode("utf-8"))
    except Exception:
        ARGS = {}
MODE = ARGS.get("mode") or "run"
DRY = bool(ARGS.get("dry_run"))
FARSI_TAG = "فارسی\u200cساز"
MOD_TAG = "مود"
T0 = time.time()
BUDGET = float(ARGS.get("budget") or 2400)
DEADLINE = T0 + BUDGET

FARSI_RE = re.compile(r"(فارسی\s*[‌]?\s*ساز|فارسیساز|ترجمه\s*فارسی|زیرنویس\s*فارسی|دوبله\s*فارسی|فارسی[‌ ]سازی|localization|farsi[\s-]?saz|persian\s+(sub|translat))", re.I)
MOD_RE = re.compile(r"(\bمود\b|\bمد\b|\bmod\b|mod\s+for|مودینگ|patch|پچ)", re.I)
SKIP_PATH = re.compile(r"(/category/|/tag/|/author/|/page/|/wp-|/feed|/wp-json|/cart|/checkout|/my-account|/account|/login|/signup|/register|/contact|/about|/dmca|/privacy|/terms|/search|/ads|/jobs|/request|/adv/|/publishing|/blog/?$|/shop/?$|/products?\.php$|/catalog(\.html)?/?$|/games/?$|/farisazs/?$|/downloads/?$|/forum)", re.I)
BAD_HOSTS = ("instagram.com", "twitter.com", "x.com", "facebook.com", "pinterest.", "t.me/share", "whatsapp", "youtube.com", "aparat.com", "google.com/search", "translate.google", "wordpress.org", "gravatar", "w3.org", "schema.org", "gstatic", "google-analytics", "googletagmanager", "doubleclick", "ble.ir", "splus.ir", "rubika", "eitaa", "soroush")
DL_HOST_HINTS = ("drive.google", "docs.google", "mediafire", "mega.nz", "dropbox", "onedrive", "1drv.ms", "github.com", "gitlab.com", "dl.", "download", "host", "file", "cdn", "s3.", "arvan", "upload", "up.", "myket", "cafebazaar", "apkpure", "storage", "server", "short", "s2.", "s3.", "s4.", "dl-cdn", "hub.", "link.", "get.", "filedl", "dls", "pgupgame", "dlget", "dlhas", "mehrfile", "pirategames", "farsroid", "soft98", "magmovie", "evagame", "thesuperboffers", "archive.org", "daramet", "parsion")
FILE_EXT = (".zip", ".rar", ".7z", ".apk", ".iso", ".tar", ".gz", ".part", ".bin", ".pdf", ".mobi", ".cbz")
SKIP_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".ico", ".css", ".js", ".json", ".xml", ".woff", ".woff2", ".ttf", ".mp4", ".webm", ".mkv", ".avi", ".mov", ".mp3")
DL_TEXT_RE = re.compile(r"(دانلود|دریافت|لینک|Download|\bDL\b|پارت|قسمت|نسخه|کرک|آپدیت|Update|Direct|سرور)", re.I)
PARSION_HOSTS = ("parsion.ir", "www.parsion.ir")
STEAM_APP_RE = re.compile(r"(?:store\.steampowered\.com|steamcommunity\.com|s\.team)/(?:app|apps)/(\d{2,9})", re.I)

PERSIAN_FOLD = str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "ؤ": "و", "ئ": "ی", "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4", "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9", "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9"})
NOISE_WORDS = {"دانلود", "بازی", "فارسی", "ساز", "فارسیساز", "فارسی‌ساز", "دوبله", "زیرنویس", "ترجمه", "کامپیوتر", "نسخه", "کرک", "شده", "رایگان", "کامل", "جدید", "لینک", "مستقیم", "حجم", "پارت", "mod", "مود", "ویندوز", "windows", "game", "games", "download", "full", "version", "repack", "update", "free", "for", "with", "and", "the", "of", "persian", "farsi", "sub", "subtitle", "translation", "localization", "patch", "پچ", "ریپک", "اورجینال", "پورتابل", "کمپرس", "در", "به", "با", "از", "را", "و", "های", "ها", "این", "آن", "یک", "pc", "Game"}
GENERIC_GAMES = {"بازی", "فارسی ساز", "فارسیساز", "دانلود", "نسخه", "کامپیوتر", "بازی جدید", "فارسی ساز بازی", "بازی فارسی ساز"}
ALIASES = {
    "هالونایت": "hollow knight", "هالو نایت": "hollow knight", "سایبرپانک": "cyberpunk", "سایبر پانک": "cyberpunk",
    "الدن رینگ": "elden ring", "الدن": "elden ring", "دارک سولز": "dark souls", "رد دد": "red dead",
    "ماینکرفت": "minecraft", "ویچر": "witcher", "اسکایریم": "skyrim", "رپو": "repo", "ریپو": "repo",
    "جی تی ای": "gta", "جی تی ای وی": "gta v", "جیتیا": "gta", "تریلی": "terraria", "تراریا": "terraria",
    "گرند اتو": "gta", "فورتنایت": "fortnite", "کالاف": "call of duty", "کالاف دیوتی": "call of duty",
    "بتل": "battlefield", "پابجی": "pubg", "رزیدنت ایول": "resident evil", "گاد اف وار": "god of war",
    "اسپایدرمن": "spider-man", "اسپایدر من": "spider-man", "سایبرپانک 2077": "cyberpunk 2077",
    "دارک سولز ریمستر": "dark souls remastered", "دارک سولز 3": "dark souls 3", "کروسیدر کینگز": "crusader kings",
    "ریزیدنت": "resident evil", "دوتا": "dota 2", "والورانت": "valorant", "ایپکس": "apex legends",
    "پالت": "palworld", "پالورد": "palworld", "میپل": "mafia", "مافیا": "mafia", "دان استارو": "don't starve",
    "دانستارو": "don't starve", "دان استارو تاگدر": "don't starve together",
}


def http_get(url, timeout=10, limit=400000, headers=None, as_json=False):
    hdr = {"User-Agent": UA, "Accept-Language": "fa,en;q=0.8"}
    if as_json:
        hdr["Accept"] = "application/json,*/*;q=0.8"
    else:
        hdr["Accept"] = "text/html,application/xhtml+xml,*/*;q=0.8"
    if headers:
        hdr.update(headers)
    req = urllib.request.Request(url, headers=hdr)
    try:
        with OPENER.open(req, timeout=timeout) as r:
            raw = r.read(limit)
            out = {"ok": True, "status": r.status, "url": r.geturl() or url,
                   "ct": r.headers.get("Content-Type") or "", "raw": raw}
            if as_json:
                try:
                    out["json"] = json.loads(raw.decode("utf-8", "replace"))
                except Exception:
                    out["json"] = None
            return out
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "error": "http"}
    except Exception as e:
        return {"ok": False, "status": 0, "error": type(e).__name__}


def page_text(res):
    """Charset-aware decode of a fetched page (fixes Persian mojibake)."""
    if not res or not res.get("ok"):
        return ""
    raw = res.get("raw") or b""
    try:
        from app.services import link_import
        return link_import.decode_html(raw, res.get("ct") or "")
    except Exception:
        for enc in ("utf-8", "windows-1256", "latin-1"):
            try:
                return raw.decode(enc)
            except Exception:
                continue
        return raw.decode("utf-8", "replace")


def verify_url(url, timeout=8):
    """Live check: HEAD then 1-byte ranged GET; 2xx/3xx, not a login/cart page."""
    text = str(url or "").strip()
    if not text.startswith(("http://", "https://")):
        return False, 0
    hdr = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "fa,en;q=0.8"}
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-2047"})):
        try:
            req = urllib.request.Request(text, headers={**hdr, **extra}, method=method)
            with OPENER.open(req, timeout=timeout) as r:
                status = int(getattr(r, "status", 200) or 200)
                final = (r.geturl() or text).lower()
                if not (200 <= status < 400):
                    return False, status
                if any(x in final for x in ("/login", "signin", "signin?", "/cart", "checkout", "my-account")):
                    return False, status
                ct = (r.headers.get("Content-Type") or "").lower()
                if "text/html" in ct:
                    raw = r.read(8192) if method == "GET" else b""
                    low = raw.decode("utf-8", "replace").lower() if raw else ""
                    if ("ورود به حساب" in low or "رمز عبور" in low) and ("سبد خرید" in low or "ثبت نام" in low):
                        return False, status
                return True, status
        except urllib.error.HTTPError as e:
            if method == "GET":
                return (200 <= int(e.code or 0) < 400), int(e.code or 0)
            continue
        except Exception:
            continue
    return False, 0


def check_image(url):
    r = http_get(url, timeout=10, limit=512)
    if not r.get("ok"):
        return False
    ct = (r.get("ct") or "").lower()
    return ct.startswith("image/") or len(r.get("raw") or b"") > 0


def fold(text):
    return unicodedata.normalize("NFKC", str(text or "")).translate(PERSIAN_FOLD)


def fix_text(text):
    t = str(text or "")
    try:
        from app.services import link_import
        t = link_import.fix_mojibake(t)
    except Exception:
        pass
    return fold(t)


def norm_text(text):
    v = fix_text(text).lower()
    v = re.sub(r"[\u200c\u200f\u200e]", " ", v)
    v = re.sub(r"[^\w\u0600-\u06ff]+", " ", v)
    return " ".join(v.split())


def strip_html(value):
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", str(value or ""))
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html_lib.unescape(t)
    lines = [" ".join(x.split()) for x in t.split("\n")]
    return "\n".join([x for x in lines if x]).strip()


def anchors_from_html(html, base):
    out = []
    seen = set()
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', str(html or ""), re.I | re.S):
        href = html_lib.unescape(m.group(1)).strip()
        if not href or href.startswith(("javascript:", "#", "mailto:", "tel:")):
            continue
        full = urllib.parse.urljoin(base, href)
        if full in seen:
            continue
        seen.add(full)
        text = re.sub(r"\s+", " ", strip_html(m.group(2)))[:80]
        out.append((full, text))
    return out


def iter_anchors(post):
    """Yield (url, text) from regex anchors, parsed dict anchors and raw html."""
    base = post.get("url") or ""
    seen = set()
    for item in (post.get("anchors") or []):
        if isinstance(item, dict):
            full = urllib.parse.urljoin(base, str(item.get("href") or "").strip())
            text = str(item.get("text") or "")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            full, text = urllib.parse.urljoin(base, str(item[0])), str(item[1])
        else:
            continue
        if not full or full in seen:
            continue
        seen.add(full)
        yield full, text
    if post.get("html"):
        for full, text in anchors_from_html(post["html"], base):
            if full in seen:
                continue
            seen.add(full)
            yield full, text


def url_norm(u):
    try:
        from app.services.steam_crawl import normalize_site_url
        return normalize_site_url(u)
    except Exception:
        return re.sub(r"^https?://(www\.)?", "", str(u or "").strip()).split("?")[0].rstrip("/").lower()


def clean_game_name(title):
    s = fix_text(title)
    s = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]+", " ", s)
    s = s.split("|")[0]
    s = re.sub(r"(دانلود)?\s*فارسی\s*[‌]?\s*ساز(ی)?(\s*بازی)?", " ", s, flags=re.I)
    s = re.sub(r"(زیرنویس|دوبله|ترجمه)\s*فارسی", " ", s)
    s = re.sub(r"(ترجمه|زیرنویس|دوبله)\s*بازی", " ", s)
    s = re.sub(r"\bمود\b|\bمد\b", " ", s)
    s = re.sub(r"\bv(?:er(?:sion)?)?\s*\d+(?:[.\-_]\d+)*[a-z0-9]*\b", " ", s, flags=re.I)
    words = []
    for w in re.split(r"\s+", s):
        if not w:
            continue
        if norm_text(w) in NOISE_WORDS:
            continue
        words.append(w)
    s = " ".join(words)
    s = re.sub(r"[\(\)\[\]\{\}\"'«»،,.:;!?؟\-_–—/\\|]+", " ", s)
    return " ".join(s.split()).strip()[:90]


def slug_query(url):
    try:
        path = urllib.parse.urlsplit(url).path or ""
    except Exception:
        return ""
    last = urllib.parse.unquote(path.rstrip("/").rsplit("/", 1)[-1])
    last = re.sub(r"\.(html?|php|aspx?)$", "", last)
    parts = [p for p in re.split(r"[-_\.\s]+", last) if p and p.lower() not in NOISE_WORDS and not p.isdigit()]
    return " ".join(parts)


def game_queries(title, url):
    out = []
    cleaned = clean_game_name(title)
    # digits allowed at the start (007 First Light, 7 Days to Die)
    lattice = " ".join(re.findall(r"[A-Za-z0-9][A-Za-z0-9 :'&!\-.]+", cleaned))
    lattice = re.sub(r"\s+", " ", lattice).strip(" -:_.")
    if len(lattice) >= 2:
        out.append(lattice)
    low = fix_text(title).lower()
    alias = ""
    for fa, en in sorted(ALIASES.items(), key=lambda x: -len(x[0])):
        if fa in low:
            alias = (en + " " + re.sub(r"[^\x00-\x7F]+", " ", lattice)).strip()
            break
    if alias.strip():
        out.append(alias.strip())
    sl = slug_query(url)
    if sl and len(sl) >= 3:
        out.append(sl)
    if cleaned and not out:
        out.append(cleaned)
    res = []
    for q in out:
        q = " ".join(q.split()).strip()
        if q and q.lower() not in [x.lower() for x in res] and len(q) >= 2:
            res.append(q)
    return res[:3]


def clean_description(text, title=""):
    lines = []
    seen = set()
    drop_re = re.compile(r"(اشتراک|دیدگاه|کامنت|تبلیغات|مطالب مرتبط|مطالب بیشتر|برچسب|دسته|نویسنده|تاریخ انتشار|بازدید|لینک کوتاه|کپی لینک|تلگرام|اینستاگرام|واتساپ|کانال ما|ورود|ثبت ?نام|سبد خرید|منو|جستجو|خانه|کلیه حقوق|©|دانلود از سرور|رمز فایل|پسورد|نظر بدهید|ارسال دیدگاه|پاسخ|نشانی ایمیل|وب ?سایت|ذخیره نام|نام *,|مرور|خواندن|ادامه مطلب)", re.I)
    for raw_line in fix_text(text).split("\n"):
        line = " ".join(raw_line.split()).strip()
        if len(line) < 12:
            continue
        if title and line[:40] == fix_text(title)[:40]:
            continue
        if drop_re.search(line) and len(line) < 140:
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        lines.append(line)
        if sum(len(x) for x in lines) > 1500:
            break
    return "\n".join(lines).strip()


def sanitize_tag(tag):
    t = re.sub(r"\s+", " ", str(tag or "")).strip()
    t = re.sub(r"[^\w\u0600-\u06FF#+\-.\u200c ]", " ", t, flags=re.UNICODE)
    t = " ".join(t.split())[:30].strip()
    return t if len(t) >= 2 else ""


def title_key(kind, title, appid=0):
    return (str(kind or ""), int(appid or 0), norm_text(title))


def build_index(db):
    from app import models as M
    idx = {"urls": set(), "appids": set(), "titles": set(), "src_appids": set(), "by_url": {}}
    for r in db.query(M.DownloadListing).all():
        urls = [r.source_site_url] + [p.get("url") for p in (r.download_parts or []) if isinstance(p, dict)]
        for u in urls:
            n = url_norm(u)
            if n:
                idx["urls"].add(n)
                idx["by_url"][n] = r
        t = norm_text(r.title)
        appid = 0
        try:
            appid = int(r.steam_appid or 0)
        except Exception:
            appid = 0
        if t:
            idx["titles"].add(title_key(r.kind, r.title, appid))
            idx["titles"].add(title_key(r.kind, r.title, 0))
        if appid:
            idx["appids"].add((r.kind, appid))
            idx["src_appids"].add((r.kind, appid, int(r.source_id or 0)))
    return idx


def index_add(idx, row):
    urls = [row.source_site_url] + [p.get("url") for p in (row.download_parts or []) if isinstance(p, dict)]
    for u in urls:
        n = url_norm(u)
        if n:
            idx["urls"].add(n)
            idx["by_url"][n] = row
    t = norm_text(row.title)
    appid = 0
    try:
        appid = int(row.steam_appid or 0)
    except Exception:
        appid = 0
    if t:
        idx["titles"].add(title_key(row.kind, row.title, appid))
        idx["titles"].add(title_key(row.kind, row.title, 0))
    if appid:
        idx["appids"].add((row.kind, appid))
        idx["src_appids"].add((row.kind, appid, int(row.source_id or 0)))


# ---- discovery ------------------------------------------------------------------------

def discover_wp(base, max_posts):
    cats = []
    r = http_get(base.rstrip("/") + "/wp-json/wp/v2/categories?per_page=100", as_json=True, timeout=10)
    if isinstance(r.get("json"), list):
        cats = r["json"]
    wanted = [c for c in cats if isinstance(c, dict) and re.search(r"(فارسی|فارس|ترجمه|زیرنویس|دوبله|مود|mod|localization|farsi|patch|پچ)", (str(c.get("name") or "") + " " + str(c.get("slug") or "")), re.I) and int(c.get("count") or 0) > 0]
    posts = []

    def fetch(params):
        url = base.rstrip("/") + "/wp-json/wp/v2/posts?" + urllib.parse.urlencode(params)
        rr = http_get(url, as_json=True, limit=900000, timeout=12)
        data = rr.get("json")
        return data if isinstance(data, list) else []

    if wanted:
        ids = ",".join(str(c.get("id")) for c in wanted[:6])
        posts = fetch({"categories": ids, "per_page": min(30, max_posts * 2), "_fields": "link,title,content,excerpt,date"})
    if not posts:
        for term in ("فارسی ساز", "فارسیساز", "ترجمه", "مود"):
            posts = fetch({"search": term, "per_page": min(20, max_posts * 2), "_fields": "link,title,content,excerpt,date"})
            if posts:
                break
    out = []
    for p in posts:
        if not isinstance(p, dict):
            continue
        link = p.get("link") or ""
        if not link:
            continue
        title_html = ((p.get("title") or {}).get("rendered")) or ""
        content = ((p.get("content") or {}).get("rendered")) or ""
        excerpt = ((p.get("excerpt") or {}).get("rendered")) or ""
        title = re.sub(r"\s+", " ", strip_html(title_html)).strip()
        text = strip_html(content) or strip_html(excerpt)
        out.append({"url": link, "title": title, "text": text, "html": content,
                    "anchors": anchors_from_html(content, link), "kind": "wp"})
        if len(out) >= max_posts * 2:
            break
    return out


def discover_generic(base, max_posts, post_filter=None):
    host0 = (urllib.parse.urlsplit(base).hostname or "").lower().replace("www.", "")
    entry_links = []

    def same_host(u):
        h = (urllib.parse.urlsplit(u).hostname or "").lower().replace("www.", "")
        return h == host0

    r = http_get(base, timeout=10, limit=300000)
    if not r.get("ok"):
        return []
    html = page_text(r)
    page_url = r.get("url") or base
    anchors = anchors_from_html(html, page_url)
    entry_kw = re.compile(r"(فارسی|farsi|مود|mod|محصولات|product|catalog|آرشیو|games|shop|دانلود|download)", re.I)
    entries = [page_url]
    for full, text in anchors:
        if not same_host(full):
            continue
        if not entry_kw.search((urllib.parse.unquote(full) + " " + text)):
            continue
        low = (urllib.parse.urlsplit(full).path or "").lower()
        if any(x in low for x in ("catalog", "products", "/shop", "/games", "farisazs", "/product-category/", "/category/", "/tag/", "download", "/mod")):
            if full not in entries and len(entries) < 5:
                entries.append(full)
    cand = []
    seen = set()

    def collect(page_html, purl):
        for full, text in anchors_from_html(page_html, purl):
            if not same_host(full):
                continue
            path = urllib.parse.urlsplit(full).path or "/"
            low_p = path.lower()
            if path == "/" or SKIP_PATH.search(full):
                continue
            if low_p.endswith(SKIP_EXT) or low_p.endswith((".exe", ".msi")):
                continue
            if post_filter and not post_filter(full, text):
                continue
            key = url_norm(full)
            if key in seen:
                continue
            seen.add(key)
            cand.append((full, text))

    collect(html, page_url)
    for e in entries[1:]:
        if time.time() > DEADLINE:
            break
        rr = http_get(e, timeout=10, limit=300000)
        if rr.get("ok"):
            collect(page_text(rr), rr.get("url") or e)
        if len(cand) >= max_posts * 2:
            break
    return [{"url": u, "title": t, "discover": True} for u, t in cand[: max_posts * 2]]


def discover_parsion(base, max_posts):
    def same_host(u):
        return (urllib.parse.urlsplit(u).hostname or "").lower().replace("www.", "") == "parsion.ir"

    def is_product(u):
        path = (urllib.parse.urlsplit(u).path or "/").strip("/")
        return bool(re.fullmatch(r"[0-9a-f]{20,32}", path, re.I))

    r = http_get(base, timeout=10, limit=300000)
    if not r.get("ok"):
        return []
    html = page_text(r)
    anchors = anchors_from_html(html, r.get("url") or base)
    cand, seen, tag_pages = [], set(), []

    def add(url, text):
        key = url_norm(url)
        if key in seen:
            return
        seen.add(key)
        cand.append({"url": url, "title": (text or "").strip()[:110], "discover": True})

    for full, text in anchors:
        if not same_host(full):
            continue
        if is_product(full):
            add(full, text)
        elif "/tag/" in (urllib.parse.urlsplit(full).path or "") and full not in tag_pages and len(tag_pages) < 4:
            tag_pages.append(full)
    for t in tag_pages:
        if len(cand) >= max_posts * 2 or time.time() > DEADLINE:
            break
        rr = http_get(t, timeout=10, limit=300000)
        if not rr.get("ok"):
            continue
        for full, text in anchors_from_html(page_text(rr), rr.get("url") or t):
            if same_host(full) and is_product(full):
                add(full, text)
                if len(cand) >= max_posts * 2:
                    break
    return cand[: max_posts * 2]


def candidate_topic(title, text):
    blob = fix_text(str(title or "") + "\n" + str(text or "")[:2500])
    is_farsi = bool(FARSI_RE.search(blob))
    is_mod = bool(MOD_RE.search(fix_text(title))) or bool(re.search(r"(/mods?/|/mod/|download-mod|\bمود\b)", blob, re.I))
    return is_farsi, is_mod


# ---- steam ----------------------------------------------------------------------------

_steam_cache = {}
_appid_from_url_cache = {}


def appid_from_urls(*urls):
    for u in urls:
        text = str(u or "")
        if not text:
            continue
        m = STEAM_APP_RE.search(text)
        if m:
            return int(m.group(1))
    return 0


def _name_tokens(text):
    return {w for w in norm_text(text).split() if len(w) >= 3 or w.isdigit()}


def _match_is_plausible(query, st_name):
    """Reject wrong Steam matches (e.g. 1802900 Fragile Fighter for 007 First Light)."""
    qn = norm_text(query)
    sn = norm_text(st_name)
    if not qn or not sn:
        return False
    if qn in sn or sn in qn:
        return True
    try:
        from app.services.steam_crawl import title_score
        score = float(title_score(st_name, query))
        if score >= 0.82:
            return True
    except Exception:
        import difflib
        if difflib.SequenceMatcher(None, qn, sn).ratio() >= 0.82:
            return True
    q_tokens = _name_tokens(query)
    s_tokens = _name_tokens(st_name)
    common = q_tokens & s_tokens
    # at least half of the shorter title's meaningful tokens must overlap
    if common and len(common) >= max(1, min(len(q_tokens), len(s_tokens)) // 2):
        return True
    return False


def steam_for(post, title, queries):
    from app.services import steam_import
    appid = appid_from_urls(post.get("url"), post.get("html") if isinstance(post.get("html"), str) else "")
    if not appid:
        try:
            from app.services import par30_steam_map
            mapped = par30_steam_map.appid_for(url=post.get("url") or "", title=title or "")
            if mapped:
                appid = int(mapped)
        except Exception:
            appid = 0
    if appid:
        lk = {}
        try:
            lk = steam_import.lookup(int(appid))
        except Exception:
            lk = {}
        if lk.get("ok"):
            return {"appid": int(appid), "score": 1.0, "lookup": lk, "query": title, "via": "url_or_map"}
    for q in queries:
        key = norm_text(q)
        if not key or len(key) < 2:
            continue
        if key in _steam_cache:
            hit = _steam_cache[key]
        else:
            hit = {}
            m = {}
            try:
                m = steam_import.match_title(q) or steam_import.match_title(q, threshold=0.78)
            except Exception:
                m = {}
            if m and m.get("appid"):
                try:
                    lk = steam_import.lookup(int(m["appid"]))
                except Exception:
                    lk = {}
                if lk.get("ok") and _match_is_plausible(q, lk.get("name") or ""):
                    hit = {"appid": int(m["appid"]), "score": m.get("score"), "lookup": lk, "query": q, "via": "match"}
            _steam_cache[key] = hit
        if hit:
            return hit
    return {}


def steam_cover_url(appid, lookup):
    from app.services import steam_import
    cands = []
    try:
        cands = list(steam_import.cover_candidates(int(appid), lookup or {}))
    except Exception:
        cands = []
    preferred = [
        f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900_2x.jpg",
        f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
    ]
    seen = set()
    for u in preferred + [c for c in cands if isinstance(c, str)]:
        if u in seen or not u.startswith("http"):
            continue
        seen.add(u)
        if check_image(u):
            return u
    return ""


# ---- listing build --------------------------------------------------------------------

def build_payload(src, post, kind, steam, cover, parts, text_clean, game_title, version, size, fmt, pw, requirements):
    st_name = (steam.get("lookup") or {}).get("name") or ""
    summary_src = text_clean[:240].strip()
    gen_summary = f"فارسی\u200cساز بازی {st_name or game_title} از {src['name']} همراه با لینک دانلود مستقیم و بررسی\u200cشده."
    if kind == "mod":
        gen_summary = f"مود {game_title} از {src['name']} همراه با لینک دانلود مستقیم و بررسی\u200cشده."
    summary = summary_src if len(summary_src) >= 40 else gen_summary
    summary = summary[:240]
    desc = text_clean[:600].strip()
    if len(desc) < 60:
        desc = (gen_summary + "\n" + desc).strip()[:600]
    notes = []
    if version:
        notes.append(f"نسخه: {version}")
    if size:
        notes.append(f"حجم: {size}")
    if fmt:
        notes.append(f"فرمت: {fmt}")
    if pw:
        notes.append(f"رمز فایل: {pw}")
    notes.append(f"منبع: {src['name']} — {post['url']}")
    req_min, req_rec = requirements
    body = (desc + "\n\n" + "\n".join(notes)).strip()
    if req_min:
        body += "\n\nحداقل سیستم مورد نیاز:\n" + req_min
    if req_rec:
        body += "\n\nسیستم پیشنهادی:\n" + req_rec
    body = body[:19000]
    if kind == "localization":
        title = f"فارسی\u200cساز {st_name or game_title}"
    else:
        title = (post.get("title") or game_title).strip()[:110]
        if st_name and title.lower().find(st_name.lower()) == -1 and len(title) < 90:
            title = f"{title} — {st_name}"
    title = " ".join(title.split())[:120]
    if len(title) < 3:
        title = ("فارسی\u200cساز " if kind == "localization" else "مود ") + (st_name or game_title)[:100]
    tags = []

    def addtag(t):
        t = sanitize_tag(t)
        if t and t.lower() not in [x.lower() for x in tags] and len(tags) < 8:
            tags.append(t)

    addtag(FARSI_TAG if kind == "localization" else MOD_TAG)
    if st_name and len(st_name) <= 30:
        addtag(st_name)
    for g in ((steam.get("lookup") or {}).get("genres") or [])[:4]:
        addtag(g)
    if re.search(r"دوبله", post.get("text") or ""):
        addtag("دوبله فارسی")
    if re.search(r"زیرنویس", post.get("text") or ""):
        addtag("زیرنویس فارسی")
    shots = [str(u) for u in ((steam.get("lookup") or {}).get("screenshots") or []) if str(u).startswith("https://")][:5]
    images = [cover] + [s for s in shots if s != cover][:5] if cover else shots[:6]
    gallery = []
    if cover:
        gallery.append({"url": cover, "type": "image", "orientation": "portrait", "width": 1200, "height": 1800, "name": "", "thumbnail": "", "video_kind": ""})
    for s in shots:
        if s == cover:
            continue
        gallery.append({"url": s, "type": "image", "orientation": "landscape", "width": 1920, "height": 1080, "name": "", "thumbnail": "", "video_kind": ""})
    return {
        "title": title, "kind": kind, "summary": summary, "description": desc, "body": body,
        "source_site_name": src["name"][:120], "source_site_url": post["url"], "source_site_logo": "",
        "images": images, "gallery_media": gallery[:12],
        "requirements_min": (req_min or "")[:2000], "requirements_recommended": (req_rec or "")[:2000],
        "companies": [], "download_parts": parts[:6], "archive_password": (pw or "")[:120],
        "tags": tags[:8], "contributor_name": "", "file_size_label": (size or "")[:40],
        "file_format": (fmt or "")[:16], "version": (version or "")[:40], "video_url": "",
    }


def _score_anchor(full, text, page_url):
    low = full.lower()
    if not low.startswith(("http://", "https://")):
        return -1
    if low.endswith(SKIP_EXT) or any(x in low for x in ("wp-login", "add-to-cart", "?add-to-cart", "/feed", "wp-json", "javascript:")):
        return -1
    h = (urllib.parse.urlsplit(full).hostname or "").lower()
    if any(b in h for b in BAD_HOSTS):
        return -1
    if low.endswith((".exe", ".msi", ".scr", ".bat")):
        return -1
    if url_norm(full) == url_norm(page_url):
        return -1
    score = 0
    path = (urllib.parse.urlsplit(full).path or "").lower()
    if any(d in h or d in path for d in DL_HOST_HINTS):
        score += 5
    if any(low.split("?")[0].endswith(e) for e in FILE_EXT) or ".part" in path or "part1" in path:
        score += 4
    if DL_TEXT_RE.search(text or "") or DL_TEXT_RE.search(urllib.parse.unquote(path)):
        score += 3
    if re.search(r"(/download|/dl/|/dl\.|\?dl=|/get/|/file/|/go/|/redirect|/f/|/mods/download|/downloads/|/dls?/|/files?/|/l/?\?)", path):
        score += 3
    if re.search(r"(تبلیغ|ads|adv|banner|اسپانسر|کانال تلگرام ما|عضویت|ورود|ثبت نام|اینستاگرام|تلگرام ما)", text or "", re.I):
        score -= 4
    return score


def choose_parts(post, src):
    page_url = post.get("url") or ""
    # Par30Games: use the dedicated tree reader (download groups, versions, cracks)
    try:
        from app.services import link_import
        if post.get("raw") and link_import.is_par30_page(page_url):
            parsed = link_import.read_par30_post(post.get("raw"), post.get("ct") or "", page_url)
            cand_parts = []
            for g in parsed.get("download_groups") or []:
                for p in (g.get("parts") or g.get("download_parts") or []):
                    if isinstance(p, dict) and p.get("url"):
                        cand_parts.append((p["url"], str(p.get("label") or g.get("label") or "دانلود")))
            for p in parsed.get("download_parts") or []:
                if isinstance(p, dict) and p.get("url"):
                    cand_parts.append((p["url"], str(p.get("label") or "دانلود")))
            if cand_parts:
                verified = []
                def chk2(item):
                    ok, _ = verify_url(item[0])
                    return item[0], item[1], ok
                with cf.ThreadPoolExecutor(max_workers=6) as ex:
                    for u, label, ok in ex.map(chk2, cand_parts[:14]):
                        if ok:
                            verified.append((u, label))
                out = []
                used = set()
                for u, label in verified[:5]:
                    lab = f"{src['name']}: {label}"[:60]
                    if lab in used:
                        lab = f"{src['name']}: دانلود {len(out)+1}"[:60]
                    used.add(lab)
                    out.append({"label": lab, "url": u})
                if out:
                    return out
    except Exception:
        pass
    scored = []
    seen = set()
    for full, text in iter_anchors(post):
        score = _score_anchor(full, text, page_url)
        if score <= 0:
            continue
        key = url_norm(full)
        if key in seen:
            continue
        seen.add(key)
        scored.append((score, full, text))
    scored.sort(key=lambda x: -x[0])
    top = scored[:14]
    if not top:
        return []
    verified = []

    def chk(item):
        ok, _status = verify_url(item[1], timeout=8)
        return item, ok

    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for item, ok in ex.map(chk, top):
            if ok:
                verified.append((item[0], item[1], item[2] or ""))
    verified.sort(key=lambda x: -x[0])
    parts = []
    used = set()
    for score, url, text in verified:
        if len(parts) >= 5:
            break
        label_base = "دانلود مستقیم" if not text else text
        label = f"{src['name']}: {label_base}"[:60]
        if label in used:
            label = f"{src['name']}: دانلود {len(parts)+1}"[:60]
        used.add(label)
        parts.append({"label": label, "url": url})
    return parts


# ---- main processing ------------------------------------------------------------------

def process_post(db, actor, src, post, idx, stats, publish=True, dry=False):
    from app.services import steam_import, link_import, downloads as dl_svc
    from app.api import downloads as dl_api
    from app import models as M
    title = (post.get("title") or "").strip()
    text_raw = post.get("text") or ""
    if not title:
        title = (text_raw.split("\n", 1)[0] or "")[:110]
    is_farsi, is_mod = candidate_topic(title, text_raw)
    kind_hint = src.get("kind_hint") or ""
    if kind_hint == "mod":
        kind = "mod" if (is_mod or not is_farsi) else "localization"
    elif kind_hint == "localization":
        kind = "localization"
        is_farsi = True
    elif is_mod and not is_farsi:
        kind = "mod"
    elif is_farsi:
        kind = "localization"
    elif is_mod:
        kind = "mod"
    else:
        return "skip", "not_farsi_or_mod"
    if kind == "localization" and not is_farsi and not kind_hint == "localization":
        return "skip", "not_farsi"
    purl = url_norm(post["url"])
    if purl in idx["urls"]:
        existing = idx["by_url"].get(purl)
        if existing is not None and getattr(existing, "status", "") == "unpublished":
            parts0 = choose_parts(post, src)
            if parts0 and not dry:
                existing.download_parts = parts0
                try:
                    dl_svc.validate_listing_payload({k: getattr(existing, k) for k in ("title", "kind", "summary", "description", "body", "source_site_name", "source_site_url", "images", "gallery_media", "requirements_min", "requirements_recommended", "companies", "download_parts", "archive_password", "tags", "contributor_name", "file_size_label", "file_format", "version", "video_url")}, require_parts=True)
                except Exception:
                    pass
                existing.status = "approved"
                existing.moderation_note = ""
                db.commit()
                stats.setdefault("updated", []).append({"id": existing.id, "title": existing.title[:80]})
                return "updated", existing.slug
        return "skip", "dup_url"
    game_title = clean_game_name(title) or clean_game_name(text_raw[:120])
    queries = game_queries(title, post["url"])
    steam = steam_for(post, title, queries) if queries or "steampowered" in (post.get("url") or "") else {}
    if not steam:
        return "skip", "no_steam"
    appid = int(steam["appid"])
    lookup = steam["lookup"] or {}
    if (kind, appid) in idx["appids"]:
        if kind != "localization":
            return "skip", "dup_appid"
        if (kind, appid, int(src["id"])) in idx["src_appids"]:
            return "skip", "dup_src_appid"
        return "skip", "dup_appid"
    tkey = title_key(kind, title, appid)
    if tkey in idx["titles"] or title_key(kind, title, 0) in idx["titles"]:
        return "skip", "dup_title"
    # download parts: real links only (no source-page fallback)
    parts = choose_parts(post, src)
    if not parts:
        return "skip", "no_live_download"
    if any(url_norm(p["url"]) in idx["urls"] for p in parts):
        return "skip", "dup_part_url"
    cover = steam_cover_url(appid, lookup)
    if not cover:
        return "skip", "no_cover"
    text_clean = clean_description(text_raw, title)
    blob = fix_text(title + "\n" + text_raw)
    version = ""
    try:
        version = (link_import.detect_version(blob) or "")[:40]
    except Exception:
        version = ""
    if not version and kind == "localization":
        m = re.search(r"(?:نسخه|ورژن|version)\s*[:：]?\s*([\w\.\-]+)", blob, re.I)
        if m:
            version = m.group(1)[:40]
    size = ""
    try:
        size = (link_import.detect_size(blob) or "")[:40]
    except Exception:
        size = ""
    fmt = ""
    m = re.search(r"\b(RAR|ZIP|7Z|APK|ISO)\b", blob, re.I)
    if m:
        fmt = m.group(1).upper()
    pw = ""
    try:
        pw = link_import.par30_password(text_raw) or ""
    except Exception:
        pw = ""
    if not pw:
        m = re.search(r"(?:رمز|پسورد|password)\s*(?:فایل|فشرده)?\s*[:：]?\s*([A-Za-z0-9@#_.\-]{2,30})", blob, re.I)
        if m:
            pw = m.group(1)
    req_min = str(lookup.get("requirements_min") or "")[:2000]
    req_rec = str(lookup.get("requirements_recommended") or "")[:2000]
    raw = build_payload(src, post, kind, steam, cover, parts, text_clean, game_title, version, size, fmt, pw, (req_min, req_rec))
    if dry:
        stats.setdefault("would_create", []).append({"title": raw["title"][:80], "kind": kind, "src": src["name"],
                                                     "appid": appid, "parts": len(parts), "url": post["url"][:110],
                                                     "via": steam.get("via")})
        return "would_create", "dry"
    try:
        clean = dl_svc.validate_listing_payload(raw, require_parts=True)
    except Exception as e:
        return "skip", f"validate:{type(e).__name__}:{str(e)[:60]}"
    clean["steam_appid"] = int(appid)
    try:
        g = db.query(M.DownloadListing).filter(M.DownloadListing.kind == "game", M.DownloadListing.status == "approved", M.DownloadListing.steam_appid == int(appid)).order_by(M.DownloadListing.id).first()
        if g:
            clean["game_listing_id"] = g.id
    except Exception:
        pass
    src_row = db.get(M.SourceSite, int(src["id"]))
    if src_row is None:
        return "skip", "no_source_row"
    if not clean.get("source_site_name"):
        clean["source_site_name"] = src["name"][:120]
    status = "approved" if publish else "pending"
    try:
        row = dl_api._create_listing(db, None, actor, clean, status=status, sources=[src_row])
    except Exception as e:
        db.rollback()
        return "error", f"create:{type(e).__name__}:{str(e)[:120]}"
    index_add(idx, row)
    try:
        from app.services.tags import purge_unused_tags
        purge_unused_tags(db, grace_hours=24.0)
        db.commit()
    except Exception:
        pass
    stats["created"].append({"id": row.id, "title": row.title[:80], "slug": row.slug, "kind": row.kind,
                             "src": src["name"], "parts": len(row.download_parts or []),
                             "appid": appid, "url": post["url"][:110]})
    return "created", row.slug


def run():
    out = {"mode": MODE, "dry_run": DRY, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "sources": {}, "created": [], "would_create": [], "updated": [], "errors": []}
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func
    db = SessionLocal()
    stats = {"created": [], "would_create": [], "updated": []}
    try:
        actor = db.query(M.User).filter(func.lower(M.User.username) == "pally").first()
        if actor is None:
            actor = db.query(M.User).filter(M.User.role.in_(("owner", "admin"))).order_by(M.User.id.asc()).first()
        if actor is None and not DRY:
            out["errors"].append("no actor")
            return out
        src_rows = db.query(M.SourceSite).filter(M.SourceSite.kind == "source", M.SourceSite.is_active.is_(True)).order_by(M.SourceSite.sort_order).all()
        ids = ARGS.get("ids")
        if ids:
            wanted = set(int(x) for x in ids)
            src_rows = [s for s in src_rows if s.id in wanted]
        max_per = int(ARGS.get("max_per_source") or 8)
        publish = bool(ARGS.get("publish", True))
        idx = build_index(db)
        out["index_sizes"] = {k: len(v) for k, v in idx.items() if k != "by_url"}
        for s in src_rows:
            if time.time() > DEADLINE:
                break
            if (s.name or "").strip().lower() in ("pally", "ritro") or (s.url or "").startswith("https://ritrohub.ir"):
                continue
            host = (urllib.parse.urlsplit(s.url or "").hostname or "").lower()
            if host in ("archive.org", "www.archive.org"):
                continue
            if "t.me" in host or "telegram" in host:
                out["sources"][str(s.id)] = {"id": s.id, "name": s.name, "skipped": {"telegram_source": 1}}
                continue
            src = {"id": s.id, "name": s.name, "url": s.url}
            if host in PARSION_HOSTS:
                src["kind_hint"] = "localization"
                src["parsion"] = True
            lname = (s.name or "").lower() + " " + (s.url or "").lower()
            if any(x in lname for x in ("nexusmods", "moddb", "nexus mods", "mod db", "moddingway", "moddingarena", "مودینگ")):
                src["kind_hint"] = "mod"
            if any(x in lname for x in ("farsiplaysub", "persianlingo", "parsiquest", "poormaz", "magbaazi", "evagame")):
                src["kind_hint"] = "localization"
            st = {"id": s.id, "name": s.name, "discovered": 0, "created": 0, "would_create": 0, "skipped": {}, "errors": []}
            out["sources"][str(s.id)] = st
            try:
                cands = []
                wp = None if src.get("parsion") else discover_wp(s.url, max_per)
                if wp:
                    cands = wp
                else:
                    def pf(full, text, _src=src):
                        low = urllib.parse.unquote(full + " " + text).lower()
                        return bool(re.search(r"(فارسی|farsi|ترجمه|زیرنویس|دوبله|مود|mod|دانلود|download|product|game|/dl/|/download/|/farsisaz)", low))
                    generic = (discover_parsion(s.url, max_per) if src.get("parsion") else discover_generic(s.url, max_per, pf))
                    for g in generic:
                        if time.time() > DEADLINE:
                            break
                        rr = http_get(g["url"], timeout=10, limit=350000)
                        if not rr.get("ok"):
                            continue
                        html = page_text(rr)
                        parsed = None
                        try:
                            from app.services import link_import
                            parsed = link_import.parse_html(rr.get("raw", b""), rr.get("ct", ""), rr.get("url") or g["url"])
                        except Exception:
                            parsed = None
                        tt = ((g.get("title") if src.get("parsion") else "") or (parsed or {}).get("title")
                              or g.get("title") or "")
                        tx = (parsed or {}).get("body") or strip_html(html)
                        cands.append({"url": rr.get("url") or g["url"], "title": tt, "text": tx, "html": html,
                                      "raw": rr.get("raw", b""), "ct": rr.get("ct", ""),
                                      "anchors": (parsed or {}).get("anchors") or anchors_from_html(html, rr.get("url") or g["url"]), "kind": "html"})
                st["discovered"] = len(cands)
                for c in cands:
                    if time.time() > DEADLINE:
                        break
                    try:
                        res, detail = process_post(db, actor, src, c, idx, stats, publish, dry=DRY)
                    except Exception as e:
                        res, detail = "error", f"{type(e).__name__}:{str(e)[:100]}"
                    if res == "created":
                        st["created"] += 1
                    elif res == "would_create":
                        st["would_create"] += 1
                    else:
                        st["skipped"][detail] = st["skipped"].get(detail, 0) + 1
            except Exception as e:
                st["errors"].append(f"{type(e).__name__}:{str(e)[:140]}")
        out["created"] = stats.get("created", [])
        out["would_create"] = stats.get("would_create", [])
        out["updated"] = stats.get("updated", [])
        out["counts_after"] = {}
        for stt, k, n in db.query(M.DownloadListing.status, M.DownloadListing.kind, func.count(M.DownloadListing.id)).group_by(M.DownloadListing.status, M.DownloadListing.kind).all():
            out["counts_after"].setdefault(str(stt), {})[str(k)] = int(n)
    except Exception as e:
        out["errors"].append(f"main:{type(e).__name__}:{str(e)[:200]}")
    finally:
        try:
            db.close()
        except Exception:
            pass
    out["elapsed"] = int(time.time() - T0)
    return out


def main():
    out = run()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"), flush=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
