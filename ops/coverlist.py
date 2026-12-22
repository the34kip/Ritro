import sys, os, json, gzip, base64, re
from urllib.parse import urlsplit
sys.path.insert(0, "/app")


def main():
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    out = {"total": 0, "by_kind": {}, "steam_covers": [], "local_covers": [], "other_covers": [], "no_cover": [],
           "steam_gallery_extra": 0, "steam_hosts": {}}
    try:
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        out["total"] = len(rows)
        for row in rows:
            imgs = list(row.images or [])
            first = str(imgs[0]).strip() if imgs else ""
            rec = {"id": row.id, "slug": row.slug, "title": row.title, "status": str(row.status), "kind": str(row.kind),
                   "cover": first, "when": row.published_at.isoformat() if getattr(row, "published_at", None) else None}
            host = ""
            if first.startswith("http"):
                try:
                    host = urlsplit(first).netloc.lower()
                except Exception:
                    host = "?"
            if not first:
                out["no_cover"].append(rec)
            elif first.startswith("/data/uploads/serve") or first.startswith("/data/uploads/"):
                out["local_covers"].append(rec)
            elif first.startswith("/assets/"):
                out["other_covers"].append(rec)
            elif host:
                out["steam_hosts"][host] = out["steam_hosts"].get(host, 0) + 1
                if "steamstatic" in host or "steamcdn" in host or "steampowered" in host or "akamai" in host or "cloudflare" in host:
                    out["steam_covers"].append(rec)
                else:
                    out["other_covers"].append(rec)
            else:
                rec["cover"] = first[:120]
                out["other_covers"].append(rec)
            # extra steam gallery images after the cover
            gm = row.gallery_media or []
            for item in gm:
                if isinstance(item, dict):
                    u = str(item.get("url") or "")
                    if u.startswith("http") and "steamstatic" in u:
                        out["steam_gallery_extra"] += 1
            for u in imgs[1:]:
                if isinstance(u, str) and u.startswith("http") and "steamstatic" in u:
                    out["steam_gallery_extra"] += 1
        out["counts"] = {"steam_covers": len(out["steam_covers"]), "local_covers": len(out["local_covers"]),
                         "other_covers": len(out["other_covers"]), "no_cover": len(out["no_cover"])}
        out["steam_covers_approved"] = [r for r in out["steam_covers"] if r["status"] == "approved"]
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
