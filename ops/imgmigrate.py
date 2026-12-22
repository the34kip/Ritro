import sys, os, json, gzip, base64, re, hashlib, urllib.request, urllib.parse
from pathlib import Path
from urllib.parse import urlsplit, quote
sys.path.insert(0, "/app")

BASE = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"
LOCAL_RE = re.compile(r"/data/uploads/[A-Za-z0-9._/\-]+")
STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")


def _arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def _is_steam(url):
    if not isinstance(url, str) or not url.startswith("http"):
        return False
    try:
        host = urlsplit(url).netloc.lower()
    except Exception:
        return False
    return any(h in host for h in STEAM_HOSTS)


def _steam_dest(listing_id, url):
    p = urlsplit(url).path
    name = p.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        ext = "jpg"
    h = hashlib.sha1(url.encode()).hexdigest()[:8]
    return f"covers/{listing_id}-{h}.{ext}"


def _probe(url):
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "RitroHub/1.0 (images check)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                st = int(getattr(r, "status", 200) or 200)
                ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if method == "GET":
                    r.read(16)
            if method == "HEAD" and st in (403, 405, 501):
                continue
            return st, ct
        except Exception as exc:
            code = getattr(exc, "code", None)
            if method == "HEAD" and code in (403, 405, 501):
                continue
            return (int(code) if code else 0), "err:" + type(exc).__name__
    return 0, "err"


def _remote_for(rel):
    quoted = quote(rel, safe="/")
    for base, label in ((BASE, "jsdelivr"), (RAW, "raw")):
        url = f"{base}/{quoted}"
        st, ct = _probe(url)
        if st == 200 and ct.startswith("image/"):
            return url, label
    return None


def _rewrite(val, mapping):
    if isinstance(val, str):
        if val in mapping:
            return mapping[val], 1
        return val, 0
    if isinstance(val, list):
        total = 0
        out = []
        for item in val:
            new, n = _rewrite(item, mapping)
            total += n
            out.append(new)
        return out, total
    if isinstance(val, dict):
        total = 0
        out = {}
        for k, v in val.items():
            new, n = _rewrite(v, mapping)
            total += n
            out[k] = new
        return out, total
    return val, 0


def main():
    mode = _arg() or "dry"
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    out = {"mode": mode, "local_paths": 0, "steam_cover_urls": 0, "mapped": 0, "skipped": [], "via": {"jsdelivr": 0, "raw": 0},
           "listings_changed": 0, "refs_changed": 0}
    try:
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        paths = set()
        steam_urls = []
        for row in rows:
            blob = json.dumps([row.images or [], row.gallery_media or [], row.pro_appearance or {}], ensure_ascii=False)
            paths.update(LOCAL_RE.findall(blob))
            imgs = list(row.images or [])
            if imgs and _is_steam(str(imgs[0])):
                steam_urls.append((int(row.id), str(imgs[0])))
        out["local_paths"] = len(paths)
        out["steam_cover_urls"] = len(steam_urls)
        mapping = {}
        seen = set()
        for p in sorted(paths):
            rel = p[len("/data/uploads/"):]
            hit = _remote_for(rel)
            if hit:
                mapping[p] = hit[0]
                out["mapped"] += 1
                out["via"][hit[1]] += 1
            else:
                out["skipped"].append(p)
        for lid, url in steam_urls:
            if url in seen:
                continue
            seen.add(url)
            dest = _steam_dest(lid, url)
            hit = _remote_for(dest)
            if hit:
                mapping[url] = hit[0]
                out["mapped"] += 1
                out["via"][hit[1]] += 1
            else:
                out["skipped"].append(url[:120])
        for row in rows:
            imgs, c1 = _rewrite(list(row.images or []), mapping)
            gm, c2 = _rewrite(list(row.gallery_media or []), mapping)
            pa, c3 = _rewrite(row.pro_appearance, mapping) if row.pro_appearance else (row.pro_appearance, 0)
            refs = c1 + c2 + c3
            if refs:
                out["listings_changed"] += 1
                out["refs_changed"] += refs
                if mode in ("apply", "apply+cleanup"):
                    row.images = imgs
                    row.gallery_media = gm
                    row.pro_appearance = pa
        if mode in ("apply", "apply+cleanup"):
            db.commit()
            out["committed"] = True
        # post-check: how many listings still have a Steam/hotlinked cover or local cover
        remain_steam = 0
        remain_local = 0
        sample = None
        for row in rows:
            im = list(row.images or [])
            first = str(im[0]) if im else ""
            if _is_steam(first):
                remain_steam += 1
            elif first.startswith("/data/uploads/"):
                remain_local += 1
            if sample is None and first.startswith("https://cdn.jsdelivr.net/gh/the34kip/ritro-images"):
                sample = {"id": row.id, "slug": row.slug, "cover": first[:160]}
        out["remaining_steam_covers"] = remain_steam
        out["remaining_local_covers"] = remain_local
        out["sample"] = sample
        try:
            out["other_local_logos"] = ([["company", c.id, c.logo] for c in db.query(M.Company).filter(M.Company.logo.ilike('/data/uploads/%')).all()]
                                        + [["source", s.id, s.logo] for s in db.query(M.SourceSite).filter(M.SourceSite.logo.ilike('/data/uploads/%')).all()])[:20]
        except Exception as exc:
            out["other_err"] = repr(exc)
        if mode == "apply+cleanup":
            front = Path(os.getenv("FRONTEND_DIR") or "/app/site")
            still = set()
            for row in db.query(M.DownloadListing).all():
                blob = json.dumps([row.images or [], row.gallery_media or [], row.pro_appearance or {}], ensure_ascii=False)
                still.update(LOCAL_RE.findall(blob))
            removed = 0
            freed = 0
            kept = []
            local_moved = [p for p in mapping if p.startswith("/data/uploads/")]
            for p in sorted(set(local_moved) - still):
                fp = front / p.lstrip("/")
                if fp.is_file():
                    try:
                        freed += fp.stat().st_size
                        fp.unlink()
                        removed += 1
                    except OSError:
                        kept.append(p)
            out["cleanup"] = {"removed": removed, "freed_bytes": freed, "kept": kept[:10], "still_referenced": sorted(still)[:10]}
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
