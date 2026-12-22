import sys, os, json, gzip, base64, re
from pathlib import Path
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import text, func


def main():
    out = {}
    db = SessionLocal()
    try:
        front = os.getenv("FRONTEND_DIR") or "/app/site"
        out["frontend_dir"] = front
        out["site_exists"] = os.path.isdir("/app/site")
        up = Path(front) / "data" / "uploads"
        out["uploads_exists"] = up.is_dir()
        try:
            out["uploads_subdirs"] = {
                d.name: {
                    "files": sum(1 for f in d.rglob("*") if f.is_file()),
                    "bytes": sum(f.stat().st_size for f in d.rglob("*") if f.is_file()),
                }
                for d in up.iterdir() if d.is_dir()
            }
        except Exception as e:
            out["uploads_err"] = repr(e)
        out["env_keys"] = sorted(k for k in os.environ if any(t in k.upper() for t in ("GITHUB", "TOKEN", "BACKUP")))
        try:
            rows = db.execute(text(
                "select key, length(value) as n from app_settings "
                "where key ilike '%github%' or key ilike '%token%' or key ilike '%backup%'"
            )).all()
            out["settings_keys"] = [[r[0], int(r[1] or 0)] for r in rows]
        except Exception as e:
            out["settings_err"] = repr(e)
        DL = M.DownloadListing
        listings = db.query(DL).all()
        out["listings_total"] = len(listings)
        out["status_counts"] = {str(st): int(n) for st, n in db.query(DL.status, func.count(DL.id)).group_by(DL.status).all()}
        stats = {}
        paths = {}
        loc_listings = 0
        per_kind = {}
        for row in listings:
            imgs = list(row.images or [])
            gm = list(row.gallery_media or [])
            blob = json.dumps([imgs, gm], ensure_ascii=False)
            found = set(re.findall(r"/data/uploads/[A-Za-z0-9._/\-]+", blob))
            if found:
                loc_listings += 1
                per_kind[str(row.status) + ":" + str(row.kind)] = per_kind.get(str(row.status) + ":" + str(row.kind), 0) + 1
            for p in found:
                paths[p] = paths.get(p, 0) + 1
                parts = p.split("/")
                sub = parts[3] if len(parts) > 4 else "?"
                st = stats.setdefault(sub, {"refs": 0, "files": 0, "bytes": 0, "missing": 0})
                st["refs"] += 1
                fp = Path(front) / p.lstrip("/")
                if fp.is_file():
                    st["files"] += 1
                    st["bytes"] += fp.stat().st_size
                else:
                    st["missing"] += 1
        out["listings_with_local_images"] = loc_listings
        out["local_by_status_kind"] = per_kind
        out["unique_local_paths"] = len(paths)
        out["by_subdir"] = stats
        out["sample_paths"] = sorted(paths)[:25]
        sample_gm = next((r.gallery_media for r in listings if r.gallery_media), None)
        out["gallery_media_sample"] = json.dumps(sample_gm, ensure_ascii=False)[:800] if sample_gm else None
        sample_imgs = next((r.images for r in listings if r.images), None)
        out["images_sample"] = json.dumps(sample_imgs, ensure_ascii=False)[:500] if sample_imgs else None
        out["disk_total"] = 0
        try:
            out["disk_free_gb"] = round(os.statvfs("/app/site").f_bavail * os.statvfs("/app/site").f_frsize / 1e9, 2)
        except Exception as e:
            out["disk_err"] = repr(e)
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
