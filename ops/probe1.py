"""Discovery probe: dump active sources, current listings, and reachability of each source site."""
import sys, json, base64, zlib, re, socket
import urllib.request, urllib.error, urllib.parse
sys.path.insert(0, "/app")
socket.setdefaulttimeout(12)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def get(url, timeout=12):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "fa,en;q=0.8",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(400000)
            ct = r.headers.get("Content-Type") or ""
            return {"status": r.status, "url": r.geturl(), "ct": ct, "len": len(raw), "raw": raw}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "url": url, "error": "http"}
    except Exception as e:
        return {"status": 0, "url": url, "error": type(e).__name__ + ":" + str(e)[:80]}


def decode(raw, ct):
    m = re.search(r"charset=([\w-]+)", ct or "", re.I)
    enc = m.group(1) if m else "utf-8"
    try:
        return raw.decode(enc, "replace")
    except Exception:
        return raw.decode("utf-8", "replace")


def title_of(html):
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else ""


def links_of(html, base):
    out = []
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        href = m.group(1).strip()
        text = re.sub(r"<[^>]+>", " ", m.group(2))
        text = re.sub(r"\s+", " ", text).strip()[:80]
        if href.startswith(("javascript:", "#", "mailto:")):
            continue
        full = urllib.parse.urljoin(base, href)
        out.append((full, text))
    return out


def main():
    out = {"sources": [], "listing_counts": {}, "recent": [], "probe": []}
    try:
        from app.db.session import SessionLocal
        from app import models as M
        from sqlalchemy import func
        db = SessionLocal()
        try:
            for s in db.query(M.SourceSite).order_by(M.SourceSite.sort_order).all():
                out["sources"].append({"id": s.id, "name": s.name, "url": s.url, "kind": s.kind,
                                       "active": bool(s.is_active), "logo": bool(s.logo)})
            DL = M.DownloadListing
            for st, k, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
                out["listing_counts"].setdefault(str(st), {})[str(k)] = int(n)
            for r in db.query(DL).filter(DL.status == "approved").order_by(DL.id.desc()).limit(40).all():
                out["recent"].append({"id": r.id, "kind": r.kind, "title": r.title[:70],
                                      "src": (r.source_site_name or "")[:40],
                                      "url": (r.source_site_url or "")[:100],
                                      "parts": len(r.download_parts or [])})
        finally:
            db.close()
    except Exception as e:
        out["db_err"] = repr(e)

    for s in out["sources"]:
        if s["kind"] != "source" or not s["url"]:
            continue
        u = s["url"]
        r = get(u)
        item = {"id": s["id"], "name": s["name"], "url": u, "status": r.get("status"),
                "final": r.get("url", ""), "error": r.get("error", ""), "bytes": r.get("len", 0)}
        if r.get("raw"):
            html = decode(r["raw"], r.get("ct", ""))
            item["title"] = title_of(html)
            links = links_of(html, r.get("url") or u)
            cand = []
            seen = set()
            for full, text in links:
                low = (full + " " + text).lower()
                if any(k in low for k in ("فارسی", "farsi", "tarjome", "translate", "translation", "mod", "دانلود", "download", "بازی", "game")):
                    key = full[:160]
                    if key in seen:
                        continue
                    seen.add(key)
                    cand.append([full[:160], text[:60]])
                    if len(cand) >= 14:
                        break
            item["links"] = cand
        out["probe"].append(item)
    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"), flush=True)


main()
