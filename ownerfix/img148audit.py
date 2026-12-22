import os, sys, json
sys.path.insert(0, "/app")
from urllib.parse import urlsplit

STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")

def is_steam(u):
    if not isinstance(u, str) or not u.startswith("http"):
        return False
    try:
        host = urlsplit(u).netloc.lower()
    except Exception:
        return False
    return any(h in host for h in STEAM_HOSTS)

def main():
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    try:
        for lid in [109] + list(range(148, 162)):
            r = db.get(M.DownloadListing, lid)
            if not r:
                print("MISSING", lid); continue
            eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).order_by(M.ListingEdition.id).all()
            imgs = list(r.images or [])
            gm = list(r.gallery_media or [])
            gurls = []
            for item in gm:
                u = item.get("url") if isinstance(item, dict) else item
                if isinstance(u, str):
                    gurls.append(u)
            steam_imgs = [u for u in imgs if is_steam(u)]
            steam_g = [u for u in gurls if is_steam(u)]
            other_g = [u for u in gurls if not is_steam(u)]
            rec = {
                "id": lid, "status": str(r.status), "kind": str(r.kind), "title": r.title,
                "version": r.version, "size": r.file_size_label,
                "n_img": len(imgs), "steam_img": steam_imgs,
                "first_img": (imgs[0][:150] if imgs else ""),
                "gallery_n": len(gm), "steam_gallery": steam_g, "other_gallery": other_g[:2],
                "ed": [[e.id, e.title, e.version, e.size_label] for e in eds],
            }
            print("L " + json.dumps(rec, ensure_ascii=False))
        any_steam = []
        for r in db.query(M.DownloadListing).order_by(M.DownloadListing.id).all():
            cnt = 0
            for u in list(r.images or []):
                if is_steam(u): cnt += 1
            for item in list(r.gallery_media or []):
                if isinstance(item, dict):
                    if is_steam(item.get("url")): cnt += 1
                    if is_steam(item.get("thumbnail")): cnt += 1
            if cnt:
                any_steam.append([int(r.id), cnt])
        print("ANY_STEAM " + json.dumps(any_steam))
    finally:
        db.close()

main()
