"""Broad live-site audit: DB state, public pages, images, download links, labels."""
import sys, os, json, base64, zlib, re, ssl, socket, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter, defaultdict
sys.path.insert(0, "/app")
socket.setdefaulttimeout(12)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
KINDMAP = {"game": "Game", "mod": "Mod", "localization": "Localization", "tool": "Tool", "featured": "Featured"}

def arg():
    raw = os.environ.get("OPS_ARG_B64") or ""
    if not raw: return {}
    try: return json.loads(base64.b64decode(raw).decode())
    except Exception: return {}

def out(obj):
    s = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(s, 9)).decode("ascii"))

CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

def probe(url, head_only=False):
    r = {"url": url, "status": 0, "err": "", "final": "", "ct": "", "method": ""}
    hdr = {"User-Agent": UA, "Accept": "*/*"}
    methods = [("HEAD", {})] if head_only else [("HEAD", {}), ("GET", {"Range": "bytes=0-1023"})]
    last = ""
    for method, extra in methods:
        try:
            req = urllib.request.Request(url, method=method, headers={**hdr, **extra})
            with urllib.request.urlopen(req, timeout=12, context=CTX) as resp:
                r["status"] = int(getattr(resp, "status", 200) or 200)
                r["final"] = resp.geturl() or url
                r["ct"] = (resp.headers.get("Content-Type") or "")[:80]
                r["method"] = method
                if method != "HEAD":
                    try: resp.read(1024)
                    except Exception: pass
                return r
        except urllib.error.HTTPError as e:
            r["status"] = int(e.code or 0); r["final"] = getattr(e, "url", "") or url; last = "HTTP %s" % e.code
            if method == "HEAD" and e.code in (400, 403, 405, 501): continue
            break
        except Exception as e:
            last = type(e).__name__ + ": " + str(e)[:140]
            continue
    r["err"] = last
    return r

def main():
    a = arg()
    res = {"at": __import__("datetime").datetime.utcnow().isoformat() + "Z"}
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    try:
        DL, ED = M.DownloadListing, M.ListingEdition
        rows = db.query(DL).order_by(DL.id).all()
        cols = [c.name for c in DL.__table__.columns]
        res["has_price_col"] = "price_toman" in cols
        def rowdict(r):
            return {
                "id": r.id, "slug": r.slug, "title": r.title, "kind": r.kind, "status": r.status,
                "source": r.source_site_name, "source_url": r.source_site_url,
                "version": r.version or "", "latest_version": getattr(r, "latest_version", "") or "",
                "file_size_label": r.file_size_label or "", "file_format": r.file_format or "",
                "price_toman": getattr(r, "price_toman", None),
                "archive_password": r.archive_password or "",
                "steam_appid": r.steam_appid, "game_listing_id": r.game_listing_id,
                "summary_len": len(r.summary or ""), "description_len": len(r.description or ""),
                "body_len": len(r.body or ""),
                "images": [str(x) for x in (r.images or [])],
                "gallery_media": r.gallery_media or [],
                "download_parts": r.download_parts or [],
                "source_site_logo": r.source_site_logo or "",
                "created_at": str(r.created_at), "published_at": str(r.published_at),
                "view_count": r.view_count, "download_count": r.download_count,
                "is_adult": getattr(r, "is_adult", False), "ai_made": bool(getattr(r, "ai_declared", False) or getattr(r, "ai_detected", False)),
                "summary": r.summary or "",
            }
        by_id = {r.id: rowdict(r) for r in rows}
        res["counts"] = {}
        for r in rows:
            res["counts"].setdefault(r.status, Counter())[r.kind] += 1
        res["by_status"] = {k: dict(v) for k, v in res["counts"].items()}
        res["by_status_total"] = {k: sum(v.values()) for k, v in res["counts"].items()}
        eds = db.query(ED).order_by(ED.id).all()
        ed_by = defaultdict(list)
        for e in eds:
            ed_by[e.listing_id].append({
                "id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title or "",
                "version": e.version or "", "size_label": e.size_label or "", "file_format": e.file_format or "",
                "notes": (e.notes or "")[:80], "parts": e.download_parts or [], "pw": e.archive_password or "",
                "is_default": bool(e.is_default), "sort_order": e.sort_order,
            })
        for lid, d in by_id.items():
            d["editions"] = ed_by.get(lid, [])
        res["sources_count"] = db.query(M.SourceSite).count() if hasattr(M, "SourceSite") else None
        res["alembic"] = None
        try:
            from sqlalchemy import text
            res["alembic"] = db.execute(text("select version_num from alembic_version")).scalar()
        except Exception as e:
            res["alembic"] = "err " + str(e)[:80]
    finally:
        db.close()

    issues = defaultdict(list)
    size_re = re.compile(r"(\d+([.,]\d+)?\s*(MB|GB|KB|مگابایت|گیگابایت|مگ|گیگ|مگابايت|گيگابايت))", re.I)
    dup_re = re.compile(r"\(\s*\d+\s*\)\s*\(\s*\d+\s*\)")
    def norm_part(p):
        if isinstance(p, dict):
            return {"label": str(p.get("label") or ""), "url": str(p.get("url") or "").strip(), "hosted": bool(p.get("hosted"))}
        return {"label": "", "url": "", "hosted": False}

    approved_ids = []
    for lid, d in by_id.items():
        if d["status"] != "approved":
            continue
        kind = d["kind"]
        approved_ids.append(lid)
        d["path"] = "/" + urllib.parse.quote(d["slug"], safe="-") + "/" + KINDMAP.get(kind, kind.title()) + "/" + str(lid)
        d["kindmap_ok"] = kind in KINDMAP
        imgs = d["images"] + [str((g or {}).get("url") or "") for g in d["gallery_media"] if isinstance(g, dict)]
        imgs = [u for u in imgs if u]
        d["image_refs"] = len(set(imgs))
        d["steamstatic_refs"] = sum(1 for u in set(imgs) if "steamstatic" in u or "akamaihd" in u)
        d["local_refs"] = sum(1 for u in set(imgs) if u.startswith("/data/"))
        d["jsdelivr_refs"] = sum(1 for u in set(imgs) if "cdn.jsdelivr.net" in u)
        if d["steamstatic_refs"]: issues["steamstatic_images"].append(lid)
        if d["local_refs"]: issues["local_data_images"].append(lid)
        if not d["images"]: issues["no_images"].append(lid)
        elif not d["images"][0].startswith("http"): issues["cover_not_http"].append(lid)
        if d["summary_len"] == 0: issues["no_summary"].append(lid)
        if d["body_len"] == 0: issues["no_body"].append(lid)
        elif d["body_len"] < 80: issues["tiny_body"].append(lid)
        allparts = [norm_part(p) for p in d["download_parts"]]
        for e in d["editions"]:
            e["parts_n"] = [norm_part(p) for p in e["parts"]]
            allparts += e["parts_n"]
        d["parts_total"] = len(allparts)
        d["editions_total"] = len(d["editions"])
        paid = bool(d.get("price_toman"))
        if d["parts_total"] == 0 and not paid:
            issues["no_download_parts"].append(lid)
        if paid and d["parts_total"] == 0:
            issues["paid_no_buy_link"].append(lid)
        size_in_label = dup_label = empty_url = False
        for p in allparts:
            if p["label"] and dup_re.search(p["label"]): dup_label = True
            if p["label"] and size_re.search(p["label"]): size_in_label = True
            if not p["url"]: empty_url = True
        if dup_label: issues["dup_part_labels"].append(lid)
        if size_in_label: issues["size_in_part_label"].append(lid)
        if empty_url: issues["empty_part_url"].append(lid)
        if d["version"] and size_re.search(d["version"]): issues["size_in_version"].append(lid)
        for e in d["editions"]:
            if not e["parts"]: issues["edition_zero_parts"].append("%d:ed%d" % (lid, e["id"]))
            for p in e["parts_n"]:
                if p["label"] and dup_re.search(p["label"]):
                    issues["dup_edition_part_labels"].append("%d:ed%d" % (lid, e["id"])); break
        if d["editions_total"] == 0 and d["parts_total"] > 0 and kind == "game": issues["info_game_no_editions"].append(lid)

    res["watch_ids"] = {str(i): (by_id[i]["status"] + "/" + by_id[i]["kind"] + "/" + by_id[i]["title"][:40] if i in by_id else "MISSING") for i in (107, 116, 138, 145)}
    res["statuses_summary"] = sorted([(d["id"], d["status"], d["kind"], d["title"][:40]) for d in by_id.values() if d["status"] != "approved"], key=lambda x: x[0])

    pages = ["https://ritrohub.ir/", "https://ritrohub.ir/downloads", "https://ritrohub.ir/download", "https://ritrohub.ir/bot",
             "https://ritrohub.ir/random", "https://ritrohub.ir/about", "https://ritrohub.ir/contact", "https://ritrohub.ir/rules",
             "https://ritrohub.ir/sitemap.xml", "https://ritrohub.ir/rss.xml", "https://ritrohub.ir/sw.js",
             "https://ritrohub.ir/launcher/launcher.json", "https://ritrohub.ir/launcher/RitroLauncher-Setup.exe",
             "https://ritrohub.ir/api/health", "https://ritrohub.ir/api/feed", "https://ritrohub.ir/api/public/listings?limit=100"]
    if a.get("pages", True):
        pres = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(probe, u, u.endswith(".exe")): u for u in pages}
            for f in as_completed(futs):
                pres[futs[f]] = f.result()
        res["page_probes"] = pres
        res["pages_bad"] = [{"url": u, "status": r["status"], "err": r["err"]} for u, r in pres.items() if r["status"] != 200]
    if a.get("listings", True):
        api_bad, page_bad = [], []
        def chk(lid):
            return lid, probe("http://127.0.0.1:8010/api/listings/%d" % lid), probe("https://ritrohub.ir" + by_id[lid]["path"])
        with ThreadPoolExecutor(max_workers=10) as ex:
            for lid, r1, r2 in ex.map(chk, approved_ids):
                if r1["status"] != 200: api_bad.append({"id": lid, "status": r1["status"], "err": r1["err"], "title": by_id[lid]["title"][:40]})
                if r2["status"] != 200: page_bad.append({"id": lid, "status": r2["status"], "err": r2["err"], "title": by_id[lid]["title"][:40], "path": by_id[lid]["path"]})
        res["api_bad"] = api_bad; res["listings_page_bad"] = page_bad
        res["listings_page_ok"] = len(approved_ids) - len(page_bad)
    try:
        with urllib.request.urlopen("http://127.0.0.1:8010/api/feed", timeout=25, context=CTX) as resp:
            feed = json.loads(resp.read().decode("utf-8"))
        rowsf = feed.get("rows") or feed.get("sections") or []
        res["feed_keys"] = list(feed.keys())[:20]
        res["feed_rows"] = len(rowsf)
        res["feed_top_picks_day"] = feed.get("top_picks_day")
        res["feed_empty_rows"] = [r.get("title") or r.get("key") or "?" for r in rowsf if not (r.get("items") or [])]
        res["feed_rows_summary"] = [{"key": r.get("key") or r.get("title"), "n": len(r.get("items") or [])} for r in rowsf][:40]
    except Exception as e:
        res["feed_error"] = str(e)[:200]

    if a.get("images", True):
        urls = set()
        for lid in approved_ids:
            d = by_id[lid]
            for u in d["images"]:
                if u.startswith("http"): urls.add(u)
            for g in d["gallery_media"]:
                if isinstance(g, dict):
                    for kk in ("url", "thumbnail"):
                        u = str(g.get(kk) or "")
                        if u.startswith("http"): urls.add(u)
        res["image_hosts"] = dict(Counter(urllib.parse.urlparse(u).netloc for u in urls))
        ulist = sorted(urls); ires = {}
        with ThreadPoolExecutor(max_workers=16) as ex:
            futs = {ex.submit(probe, u): u for u in ulist}
            for f in as_completed(futs): ires[futs[f]] = f.result()
        dead = [{"url": u, "status": r["status"], "err": r["err"]} for u, r in ires.items() if not (200 <= r["status"] < 300)]
        res["images_total"] = len(ulist); res["images_ok"] = len(ulist) - len(dead)
        res["images_dead"] = dead[:80]; res["images_dead_count"] = len(dead)
        res["images_not_image_ct"] = [u for u, r in ires.items() if 200 <= r["status"] < 300 and r["ct"] and not r["ct"].lower().startswith(("image/", "application/octet-stream", "binary/"))][:30]
        dead_set = {x["url"] for x in dead}
        aff = defaultdict(list)
        for lid in approved_ids:
            d = by_id[lid]
            for u in d["images"]:
                if u in dead_set: aff[lid].append(u)
            for g in d["gallery_media"]:
                if isinstance(g, dict) and str(g.get("url") or "") in dead_set: aff[lid].append(str(g.get("url")))
        res["listings_with_dead_images"] = {str(k): len(v) for k, v in aff.items()}
    if a.get("links", True):
        lmap = defaultdict(set)
        for lid in approved_ids:
            d = by_id[lid]
            for p in d["download_parts"]:
                pp = norm_part(p)
                if pp["url"].startswith("http"): lmap[pp["url"]].add(lid)
            for e in d["editions"]:
                for p in e["parts"]:
                    pp = norm_part(p)
                    if pp["url"].startswith("http"): lmap[pp["url"]].add(lid)
        ulist = sorted(lmap); lres = {}
        with ThreadPoolExecutor(max_workers=12) as ex:
            futs = {ex.submit(probe, u): u for u in ulist}
            for f in as_completed(futs): lres[futs[f]] = f.result()
        dead_links = [{"url": u, "status": lres[u]["status"], "err": lres[u]["err"], "ids": sorted(lmap[u])[:5]} for u in ulist if not (200 <= lres[u]["status"] < 400)]
        res["links_total"] = len(ulist); res["links_ok"] = len(ulist) - len(dead_links)
        res["links_dead_count"] = len(dead_links); res["links_dead"] = dead_links[:120]
        res["links_by_host"] = dict(Counter(urllib.parse.urlparse(u).netloc for u in ulist).most_common(30))
    try:
        with urllib.request.urlopen("https://ritrohub.ir/launcher/launcher.json", timeout=15, context=CTX) as resp:
            res["launcher_json"] = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        res["launcher_json_error"] = str(e)[:120]
    try:
        with urllib.request.urlopen("https://ritrohub.ir/api/site-content", timeout=15, context=CTX) as resp:
            sc = json.loads(resp.read().decode("utf-8"))
        res["site_content_keys"] = list(sc.keys())[:30] if isinstance(sc, dict) else type(sc).__name__
    except Exception as e:
        res["site_content_error"] = str(e)[:120]

    res["issues"] = {k: (v if len(v) <= 120 else v[:120] + ["...(%d total)" % len(v)]) for k, v in issues.items()}
    res["issue_counts"] = {k: len(v) for k, v in issues.items()}
    res["listings"] = by_id; res["approved_ids"] = approved_ids
    compact = {k: v for k, v in res.items() if k not in ("listings", "page_probes", "links_dead", "images_dead", "statuses_summary")}
    compact["listings_brief"] = [{kk: d.get(kk) for kk in ("id","title","kind","status","version","file_size_label","price_toman","parts_total","editions_total","image_refs","steamstatic_refs","local_refs","source")} for d in by_id.values() if d["status"] == "approved"]
    print(json.dumps(compact, ensure_ascii=False, default=str))
    out(res)

if __name__ == "__main__":
    main()
