import sys, os, json, gzip, base64, re
from pathlib import Path
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M


def main():
    db = SessionLocal()
    out = {"paths": [], "refs": {}, "listings": []}
    try:
        front = os.getenv("FRONTEND_DIR") or "/app/site"
        refs = {}
        for row in db.query(M.DownloadListing).order_by(M.DownloadListing.id).all():
            blob = json.dumps([row.images or [], row.gallery_media or [], row.pro_appearance or {}], ensure_ascii=False)
            found = sorted(set(re.findall(r"/data/uploads/[A-Za-z0-9._/\-]+", blob)))
            if found:
                out["listings"].append({"id": row.id, "slug": row.slug, "status": str(row.status), "kind": str(row.kind), "paths": found})
                for p in found:
                    refs[p] = refs.get(p, 0) + 1
        out["refs"] = refs
        out["paths"] = sorted(refs)
        out["files_present"] = sum(1 for p in out["paths"] if (Path(front) / p.lstrip("/")).is_file())
        out["total_bytes"] = sum((Path(front) / p.lstrip("/")).stat().st_size for p in out["paths"] if (Path(front) / p.lstrip("/")).is_file())
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
