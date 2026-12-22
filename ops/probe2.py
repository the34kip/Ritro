"""Fast probe: threaded reachability + wp-json check + candidate links per active source."""
import sys, json, base64, zlib, re, socket, concurrent.futures as cf
import urllib.request, urllib.error, urllib.parse
sys.path.insert(0, "/app")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
KW = ("فارسی", "farsi", "tarjome", "translate", "ترجمه", "زیرنویس", "دوبله", "mod", "مود", "دانلود", "download", "بازی", "game")


def get(url, timeout=6, limit=150000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/json,*/*;q=0.8", "Accept-Language": "fa,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(limit)
            return {"status": r.status, "url": r.geturl(), "ct": r.headers.get("Content-Type") or "", "raw": raw}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "error": "http"}
    except Exception as e:
        return {"status": 0, "error": type(e).__name__}


def dec(raw, ct):
    m = re.search(r"charset=([\w-]+)", ct or "", re.I)
    try:
        return raw.decode(m.group(1) if m else "utf-8", "replace")
    except Exception:
        return raw.decode("utf-8", "replace")


def probe(src):
    out = {"id": src["id"], "name": src["name"], "url": src["url"]}
    u = src["url"]
    host = (urllib.parse.urlsplit(u).hostname or "").lower()
    if "t.me" in host:
        out["kind"] = "telegram"
        return out
    r = get(u)
    out["status"] = r.get("status")
    out["error"] = r.get("error", "")
    out["final"] = r.get("url", "")
    if r.get("raw"):
        ct = r.get("ct", "")
        html = dec(r["raw"], ct)
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        out["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:100] if m else ""
        out["wp"] = ("wp-content" in html) or ("wp-json" in html)
        links = []
        seen = set()
        for a in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
            href = a.group(1).strip()
            text = re.sub(r"<[^>]+>", " ", a.group(2))
            text = re.sub(r"\s+", " ", text).strip()[:60]
            if href.startswith(("javascript:", "#", "mailto:")):
                continue
            full = urllib.parse.urljoin(r.get("url") or u, href)
            low = (full + " " + text).lower()
            if any(k in low for k in KW):
                key = full[:150]
                if key not in seen:
                    seen.add(key)
                    links.append([full[:150], text[:50]])
                    if len(links) >= 12:
                        break
        out["links"] = links
    base = f"{u.rstrip('/')}/"
    j = get(base + "wp-json/wp/v2/posts?per_page=1&_fields=id,link,title", timeout=6, limit=40000)
    out["wprest"] = j.get("status")
    if j.get("status") == 200 and j.get("raw"):
        try:
            data = json.loads(j["raw"].decode("utf-8", "replace"))
            if isinstance(data, list):
                out["wprest_ok"] = True
                if data:
                    out["wprest_sample"] = str((data[0].get("link") or ""))[:100]
        except Exception:
            pass
    return out


def main():
    out = {"sources": [], "counts": {}, "total_approved": 0, "recent_localization": []}
    try:
        from app.db.session import SessionLocal
        from app import models as M
        from sqlalchemy import func
        db = SessionLocal()
        try:
            for s in db.query(M.SourceSite).filter(M.SourceSite.kind == "source", M.SourceSite.is_active.is_(True)).order_by(M.SourceSite.sort_order).all():
                out["sources"].append({"id": s.id, "name": s.name, "url": s.url})
            DL = M.DownloadListing
            for st, k, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
                out["counts"].setdefault(str(st), {})[str(k)] = int(n)
            out["max_id"] = int(db.query(func.max(DL.id)).scalar() or 0)
            for r in db.query(DL).filter(DL.status == "approved", DL.kind == "localization").order_by(DL.id.desc()).limit(30).all():
                out["recent_localization"].append([r.id, (r.title or "")[:70], (r.source_site_name or "")[:30], (r.steam_appid)])
        finally:
            db.close()
    except Exception as e:
        out["db_err"] = repr(e)
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(probe, s) for s in out["sources"]]
        res = []
        for f in cf.as_completed(futs, timeout=90):
            try:
                res.append(f.result())
            except Exception as e:
                res.append({"error": repr(e)})
    res.sort(key=lambda x: x.get("id") or 0)
    out["probe"] = res
    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"), flush=True)


main()
