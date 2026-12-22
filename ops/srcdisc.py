"""Discovery for source crawling: probe active sources (WP REST, HTML links, telegram previews). Prints B64ZIP JSON."""
import sys, os, json, base64, zlib, re, socket, time, html as html_lib
import urllib.request, urllib.error, urllib.parse, ssl
import concurrent.futures as cf
sys.path.insert(0, "/app")
socket.setdefaulttimeout(8)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CTX = ssl._create_unverified_context()
OPENER = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))
CAT_RE = re.compile(r"(فارسی|فارس|ترجمه|زیرنویس|دوبله|مود|mod|localization|farsi|patch|پچ)", re.I)
KW = ("دانلود", "download", "لینک", "link", "دریافت", "drive.google", "mediafire", "mega.nz", "dl.", "file", "rar", "zip", "7z", ".apk", "پارت", "قسمت", "کرک", "نسخه")


def get(url, timeout=7, limit=300000, as_json=False):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json,text/html,*/*;q=0.8" if as_json else "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "fa,en;q=0.8"})
    try:
        with OPENER.open(req, timeout=timeout) as r:
            raw = r.read(limit)
            out = {"status": r.status, "url": r.geturl(), "ct": r.headers.get("Content-Type") or "", "raw": raw}
            if as_json:
                try: out["json"] = json.loads(raw.decode("utf-8", "replace"))
                except Exception: out["json"] = None
            return out
    except urllib.error.HTTPError as e:
        return {"status": e.code, "error": "http"}
    except Exception as e:
        return {"status": 0, "error": type(e).__name__}


def text_of(h):
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", str(h or ""))
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html_lib.unescape(t)).strip()


def anchors_of(h, base):
    out = []
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', str(h or ""), re.I | re.S):
        href = html_lib.unescape(m.group(1)).strip()
        if href.startswith(("javascript:", "#", "mailto:")): continue
        out.append((urllib.parse.urljoin(base, href), text_of(m.group(2))[:60]))
    return out


def wp_posts(base, params):
    url = base.rstrip("/") + "/wp-json/wp/v2/posts?" + urllib.parse.urlencode(params)
    r = get(url, as_json=True, limit=900000)
    d = r.get("json")
    if not isinstance(d, list): return []
    return [{"link": p.get("link") or "", "title": text_of(((p.get("title") or {}).get("rendered")) or "")[:100],
             "date": p.get("date") or "", "clen": len(((p.get("content") or {}).get("rendered")) or "")}
            for p in d if isinstance(p, dict)]


def site_probe(s):
    base = s["url"]; out = {"id": s["id"], "name": s["name"], "url": base}
    host = (urllib.parse.urlsplit(base).hostname or "").lower()
    if "nexusmods" in host or "moddb" in host:
        out["kind"] = "modsite"; out["home"] = get(base, timeout=7).get("status"); return out
    r = get(base, timeout=7)
    out["home"] = r.get("status")
    out["final"] = r.get("url", base)
    cats = []
    rc = get(base.rstrip("/") + "/wp-json/wp/v2/categories?per_page=100", as_json=True)
    if isinstance(rc.get("json"), list):
        cats = [{"id": c.get("id"), "name": (c.get("name") or "")[:40], "slug": (c.get("slug") or "")[:40], "count": c.get("count")}
                for c in rc["json"] if isinstance(c, dict)]
        out["wp"] = True
    out["cats_n"] = len(cats)
    wanted = [c for c in cats if CAT_RE.search(c["name"] + " " + c["slug"]) and (c.get("count") or 0) > 0]
    out["cats"] = [[c["id"], c["name"], c["count"]] for c in wanted[:8]]
    posts = []
    if wanted:
        posts = wp_posts(base, {"categories": ",".join(str(c["id"]) for c in wanted[:6]), "per_page": 8,
                                "_fields": "link,title,content,date"})
    if not posts:
        for term in ("فارسی ساز", "فارسیساز", "ترجمه"):
            posts = wp_posts(base, {"search": term, "per_page": 8, "_fields": "link,title,content,date"})
            if posts: break
    out["posts"] = [[p["title"], p["link"][:140], p["date"][:10], p["clen"]] for p in posts[:8]]
    if not posts and r.get("raw"):
        h = r["raw"].decode("utf-8", "replace"); links = []; seen = set()
        for full, text in anchors_of(h, base):
            hh = (urllib.parse.urlsplit(full).hostname or "").lower().replace("www.", "")
            if hh != host.replace("www.", ""): continue
            path = urllib.parse.urlsplit(full).path or "/"
            low = (full + " " + text).lower()
            if path == "/" or any(x in path.lower() for x in ("category", "/tag/", "wp-", ".css", ".js", "cart", "login", "contact", "about")): continue
            if any(k in low for k in ("فارسی", "farsi", "ترجمه", "زیرنویس", "دوبله", "مود", "mod", "دانلود", "download", "product", "game")):
                if full[:130] in seen: continue
                seen.add(full[:130]); links.append([full[:130], text[:40]])
                if len(links) >= 12: break
        out["home_links"] = links
    return out


def tg_task(s):
    from app.services import archive_search as ars
    m = re.search(r"t\.me/(?:s/)?([A-Za-z0-9_]{3,64})", s["url"])
    e = {"id": s["id"], "name": s["name"], "url": s["url"], "kind": "telegram", "channel": m.group(1) if m else ""}
    ch = e["channel"]
    try:
        page = ars.fetch_page_with_fallback("https://t.me/s/" + ch, timeout=8)
        posts = ars.parse_posts(page, channel=ch)
        e["posts"] = len(posts)
        e["last"] = [[p["id"], (p.get("text") or "")[:70].replace("\n", " "), bool(p.get("file")), bool(p.get("link"))] for p in posts[-3:]]
    except Exception as ex:
        e["err"] = str(ex)[:100]
    return e


def main():
    res = {"sites": [], "tg": [], "srcs": [], "pending": []}
    srcs = []
    try:
        from app.db.session import SessionLocal
        from app import models as M
        from sqlalchemy import func
        db = SessionLocal()
        try:
            rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "pending", M.DownloadListing.kind == "localization").order_by(M.DownloadListing.id).all()
            res["pending"] = [[r.id, (r.title or "")[:50], (r.source_site_name or "")[:20]] for r in rows[:100]]
            res["pending_n"] = len(rows)
            srcs = [{"id": s.id, "name": s.name, "url": s.url} for s in db.query(M.SourceSite).filter(M.SourceSite.kind == "source", M.SourceSite.is_active.is_(True)).order_by(M.SourceSite.sort_order).all()]
            res["counts"] = {}
            for stt, k, n in db.query(M.DownloadListing.status, M.DownloadListing.kind, func.count(M.DownloadListing.id)).group_by(M.DownloadListing.status, M.DownloadListing.kind).all():
                res["counts"].setdefault(str(stt), {})[str(k)] = int(n)
        finally:
            db.close()
    except Exception as e:
        res["db_err"] = repr(e)
    res["srcs"] = srcs
    sites = [s for s in srcs if "t.me" not in (s["url"] or "")]
    tgs = [s for s in srcs if "t.me" in (s["url"] or "")]
    pool = cf.ThreadPoolExecutor(max_workers=10)
    futs = {pool.submit(site_probe, s): s for s in sites}
    done = set()
    try:
        for f in cf.as_completed(futs, timeout=80):
            done.add(f)
            try: res["sites"].append(f.result())
            except Exception as e: res["sites"].append({"err": repr(e)})
    except cf.TimeoutError:
        pass
    for f, s in futs.items():
        if f not in done:
            res["sites"].append({"id": s["id"], "name": s["name"], "url": s["url"], "err": "timeout"})
    res["sites"].sort(key=lambda x: x.get("id") or 0)
    tfuts = {pool.submit(tg_task, s): s for s in tgs}
    tdone = set()
    try:
        for f in cf.as_completed(tfuts, timeout=50):
            tdone.add(f)
            try: res["tg"].append(f.result())
            except Exception as e: res["tg"].append({"err": repr(e)})
    except cf.TimeoutError:
        pass
    for f, s in tfuts.items():
        if f not in tdone:
            res["tg"].append({"id": s["id"], "name": s["name"], "url": s["url"], "kind": "telegram", "err": "timeout"})
    raw = json.dumps(res, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"), flush=True)
    sys.stdout.flush()
    os._exit(0)


main()
