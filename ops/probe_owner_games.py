import os, sys, json, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

IDS = [24, 25, 26, 27, 109, 110, 112, 113, 115]

def head(url):
    if not url: return None
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            return {"s": r.status, "len": r.headers.get("Content-Length"), "ct": (r.headers.get("Content-Type") or "")[:25]}
    except urllib.error.HTTPError as e:
        return {"s": e.code}
    except Exception as e:
        return {"err": type(e).__name__ + ":" + str(e)[:50]}

def steam(appid):
    try:
        url = f"https://store.steampowered.com/api/appdetails?appids={appid}&l=en&cc=us"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        v = d.get(str(appid)) or {}
        if v.get("success"):
            x = v.get("data") or {}
            return {"name": x.get("name"), "dev": x.get("developers"), "pub": x.get("publishers"),
                    "header": x.get("header_image"),
                    "ss": [s.get("path_full") for s in (x.get("screenshots") or [])][:5]}
        return {"success": False}
    except Exception as e:
        return {"err": type(e).__name__ + ":" + str(e)[:60]}

def parse_source(url):
    try:
        from app.services import link_import as li
        raw, ct, final = li.fetch_page(url, timeout=6)
        p = li.read_par30_post(raw, ct or "", url)
        return {"title": p.get("title"), "version": p.get("version"), "pw": p.get("archive_password"),
                "groups": p.get("download_groups"), "parts": len(p.get("download_parts") or [])}
    except Exception as e:
        return {"err": type(e).__name__ + ":" + str(e)[:100]}

db = SessionLocal()
items = []
for lid in IDS:
    r = db.get(M.DownloadListing, lid)
    if not r:
        items.append({"id": lid, "missing": True}); continue
    eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all()
    d = {"id": lid, "title": r.title, "slug": r.slug, "version": r.version, "latest": r.latest_version,
         "size": r.file_size_label, "fmt": r.file_format, "pw": r.archive_password, "appid": r.steam_appid,
         "company_id": r.company_id, "companies": r.companies, "images": r.images,
         "gm": [{"u": g.get("url"), "t": g.get("type"), "w": g.get("width"), "h": g.get("height")} for g in (r.gallery_media or [])],
         "parts": r.download_parts,
         "eds": [{"id": e.id, "title": e.title, "version": e.version, "size": e.size_label, "def": e.is_default, "parts": e.download_parts} for e in eds],
         "src": r.source_site_url, "tags": r.tags, "desc_head": (r.description or "")[:180]}
    items.append(d)
print("DB_DUMP", json.dumps(items, ensure_ascii=False, default=str), flush=True)

urls = set()
for d in items:
    for u in (d.get("images") or []): urls.add(u)
    for p in (d.get("parts") or []): urls.add(p.get("url"))
print("CHECKING", len(urls), "urls", flush=True)
with ThreadPoolExecutor(max_workers=12) as ex:
    st = dict(zip(urls, ex.map(head, urls)))
print("URL_STATUS", json.dumps(st, ensure_ascii=False), flush=True)

appids = sorted({int(d["appid"]) for d in items if d.get("appid")})
with ThreadPoolExecutor(max_workers=6) as ex:
    sd = dict(zip(appids, ex.map(steam, appids)))
print("STEAM", json.dumps({str(k): v for k, v in sd.items()}, ensure_ascii=False), flush=True)

with ThreadPoolExecutor(max_workers=4) as ex:
    rp = dict(zip([d["id"] for d in items], ex.map(lambda d: parse_source(d["src"]), items)))
print("REPARSE", json.dumps(rp, ensure_ascii=False, default=str), flush=True)
