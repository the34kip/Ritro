import sys, os, json, gzip, base64, re, hashlib
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, "/app")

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


def is_steam(url):
    if not isinstance(url, str) or not url.startswith("http"):
        return False
    try:
        host = urlsplit(url).netloc.lower()
    except Exception:
        return False
    return any(h in host for h in STEAM_HOSTS)


def dest(lid, url):
    p = urlsplit(url).path
    name = p.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        ext = "jpg"
    return f"covers/{int(lid)}-{hashlib.sha1(url.encode()).hexdigest()[:8]}.{ext}"


def main():
    from app.db.session import SessionLocal
    from app import models as M

    out = {"mode": _arg() or "state"}
    db = SessionLocal()
    try:
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        out["listings_total"] = len(rows)
        out["module_present"] = Path("/app/app/services/github_images.py").is_file()
        local_rows = []
        local_refs = set()
        steam = []
        hosts = {}
        for r in rows:
            blob = json.dumps([r.images or [], r.gallery_media or [], r.pro_appearance or {}], ensure_ascii=False, default=str)
            found = set(LOCAL_RE.findall(blob))
            if found:
                local_rows.append({"id": int(r.id), "slug": r.slug, "paths": sorted(found)})
                local_refs |= found
            imgs = list(r.images or [])
            first = str(imgs[0]).strip() if imgs else ""
            if first:
                host = urlsplit(first).netloc.lower()
                hosts[host] = hosts.get(host, 0) + 1
            if first and is_steam(first):
                steam.append({"id": int(r.id), "slug": r.slug, "url": first, "dest": dest(r.id, first)})
        out["listings_with_local"] = len(local_rows)
        out["local_rows"] = local_rows[:20]
        out["local_paths"] = sorted(local_refs)[:20]
        out["steam_covers"] = steam
        out["cover_hosts"] = hosts
        front = Path(os.getenv("FRONTEND_DIR") or "/app/site")
        out["local_files"] = {
            p: (front / p.lstrip("/")).is_file()
            for p in sorted(local_refs)[:20]
        }
        out["front_uploads_exists"] = (front / "data" / "uploads").is_dir()
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:4000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
