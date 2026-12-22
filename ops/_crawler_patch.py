"""One-shot patch: install the weekly crawler, fixed crawlsrc and backend crawler fixes."""
import base64, gzip, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACK = os.path.join(ROOT, "Ritrohub/ritrohub/Ritro_backend/R.i.s.h")


def _dec(src, dst):
    p = os.path.join(ROOT, src)
    if not os.path.isfile(p):
        print("skip missing payload", src)
        return
    data = gzip.decompress(base64.b64decode(open(p).read()))
    out = os.path.join(ROOT, dst)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    print("wrote", dst, len(data))


_dec("ops/payload/crawlsrc.py.gz.b64", "ops/crawlsrc.py")
_dec("ops/payload/weekly_crawler.py.gz.b64", "ops/weekly_crawler.py")
_dec("ops/payload/ritro-weekly.yml.gz.b64", ".github/workflows/ritro-weekly.yml")

PROBE_FN = '''def probe_link(url, *, timeout: int = 8) -> dict:
    """Light live check for crawler and health jobs: HEAD, then a ranged GET.

    Returns {"ok", "status", "final_url", "content_type", "url", "error"}.
    ok is a 2xx/3xx answer that is not a login/cart page; private hosts are refused.
    """
    text = str(url or "").strip()
    result = {"ok": False, "status": 0, "final_url": text, "content_type": "", "url": text, "error": ""}
    if not text or len(text) > 1024:
        return result
    try:
        parts = urlsplit(text)
    except ValueError:
        return result
    if (parts.scheme or "").lower() not in {"http", "https"} or not parts.hostname:
        return result
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RitroHub/1.0",
               "Accept": "*/*", "Accept-Language": "fa,en;q=0.8"}
    last = ""
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-2047"})):
        try:
            req = Request(text, method=method, headers={**headers, **extra})
            with urlopen(req, timeout=timeout) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                final = resp.geturl() or text
                ct = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                result.update({"status": status, "final_url": final, "content_type": ct})
                low = final.lower()
                if 200 <= status < 400 and not any(x in low for x in ("/login", "signin", "/cart", "checkout", "my-account")):
                    result["ok"] = True
                return result
        except Exception as exc:  # noqa: BLE001
            last = type(exc).__name__
    result["error"] = last
    return result
'''

TAGS_FN = '''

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
'''

SCRAWL_FN = '''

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
    for m in _re.finditer(r'<a[^>]+href=["\\\']([^"\\\']+)["\\\'][^>]*>(.*?)</a>', text or "", _re.I | _re.S):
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
        if _re.search(r"(دانلود|Download|\\bDL\\b|پارت|قسمت|Direct)", label or "", _re.I):
            score += 3
        if _re.search(r"(/download|/dl/|/dl\\.|\\?dl=|/get/|/file/|/go/|/redirect|/f/|/downloads/)", (urlsplit(full).path or "").lower()):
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
'''


def _append(fname, marker, code):
    path = os.path.join(BACK, fname)
    text = open(path, encoding="utf-8").read()
    if marker in text:
        print("already patched", fname)
        return
    text = text.rstrip() + "\n" + code + "\n"
    open(path, "w", encoding="utf-8").write(text)
    print("patched", fname)


def _replace(fname, pairs):
    path = os.path.join(BACK, fname)
    text = open(path, encoding="utf-8").read()
    n = 0
    for old, new in pairs:
        if old not in text:
            print("WARN missing snippet in", fname, repr(old[:60]))
            continue
        text = text.replace(old, new)
        n += 1
    open(path, "w", encoding="utf-8").write(text)
    print("replaced", fname, n)


# link_check.probe_link
p = os.path.join(BACK, "app/services/link_check.py")
t = open(p, encoding="utf-8").read()
if "def probe_link(" not in t:
    t = t.replace("__all__ = [", PROBE_FN + "\n\n__all__ = [")
    t = t.replace('"file_too_big_for_upload", "is_video_link",', '"file_too_big_for_upload", "is_video_link", "probe_link",')
    open(p, "w", encoding="utf-8").write(t)
    print("patched link_check.py")

# tags.merge_bilingual_listings
_append("app/services/tags.py", "def merge_bilingual_listings", TAGS_FN)

# steam_crawl page adapters
_append("app/services/steam_crawl.py", "def page_info(", SCRAWL_FN)

# steam_crawler: use page_info for every site, require a live download part, count no_download
_replace("app/api/steam_crawler.py", [
    ('''    post: dict = {}
    if str(match.get("site_key") or "") == "par30games" or steam_crawl.is_par30_url(post_url):
        post = steam_crawl.par30_page_info(post_url)''',
     '''    post: dict = {}
    try:
        post = steam_crawl.page_info(post_url, str(match.get("site_key") or ""))
    except Exception:
        post = {}'''),
    ('''    if not parts:
        parts = [{"label": clip_words(f"دانلود از {site_name}", 60), "url": post_url}]''',
     '''    if not parts:
        return None'''),
    ('''                draft = _create_draft_from_steam(db, actor, effective_appid, lookup, match,
                                                 build_cover=build_cover)
                counts["created"] += 1''',
     '''                draft = _create_draft_from_steam(db, actor, effective_appid, lookup, match,
                                                 build_cover=build_cover)
                if draft is None:
                    counts["skipped"] += 1
                    counts["no_download"] = int(counts.get("no_download") or 0) + 1
                    add_error(f"{title}: لینک دانلود زنده پیدا نشد")
                    save_run()
                    if delay > 0 and stop_event.wait(delay):
                        stopped = True
                        break
                    continue
                counts["created"] += 1'''),
    ('''              "failed": 0, "no_match": 0, "already": 0}''',
     '''              "failed": 0, "no_match": 0, "already": 0, "no_download": 0}'''),
    ('''                       "skipped": 0, "failed": 0, "no_match": 0, "already": 0},''',
     '''                       "skipped": 0, "failed": 0, "no_match": 0, "already": 0, "no_download": 0},'''),
])

# retire the old blob patcher + workflow so nothing overwrites the new plain crawlsrc.py
old_patch = os.path.join(ROOT, "ops/_patch_crawlsrc.py")
open(old_patch, "w", encoding="utf-8").write('print("crawlsrc patch retired: ops/crawlsrc.py is plain source now")\n')
old_wf = os.path.join(ROOT, ".github/workflows/crawlsrc-patch.yml")
if os.path.isfile(old_wf):
    os.remove(old_wf)
print("done")
