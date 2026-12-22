import os, sys, json, hashlib
from urllib.parse import urlsplit
sys.path.insert(0, "/app")

STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")

def is_steam(u):
    if not isinstance(u, str) or not u.startswith("http"):
        return False
    try:
        host = urlsplit(u).netloc.lower()
    except Exception:
        return False
    return any(h in host for h in STEAM_HOSTS)

def dest_for(lid, url, cover):
    name = urlsplit(url).path.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp"):
        ext = "jpg"
    h = hashlib.sha1(url.encode()).hexdigest()[:8]
    return f"{'covers' if cover else 'gallery'}/{lid}-{h}.{ext}"

def main():
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    rows = []
    refs = []
    status_counts = {}
    try:
        for r in db.query(M.DownloadListing).order_by(M.DownloadListing.id).all():
            lid = int(r.id)
            imgs = list(r.images or [])
            gm = list(r.gallery_media or [])
            pa = r.pro_appearance or {}
            cover_n = 1 if (imgs and is_steam(imgs[0])) else 0
            imgs_n = sum(1 for u in imgs[1:] if is_steam(u))
            gal_n = 0
            seen = set()
            if imgs and is_steam(imgs[0]):
                seen.add(imgs[0]); refs.append((dest_for(lid, imgs[0], True), imgs[0]))
            for u in imgs[1:]:
                if is_steam(u) and u not in seen:
                    seen.add(u); refs.append((dest_for(lid, u, False), u))
            for it in gm:
                if isinstance(it, dict):
                    for k in ("url", "thumbnail"):
                        u = it.get(k)
                        if is_steam(u):
                            gal_n += 1
                            if u not in seen:
                                seen.add(u); refs.append((dest_for(lid, u, False), u))
                elif isinstance(it, str) and is_steam(it):
                    gal_n += 1
                    if it not in seen:
                        seen.add(it); refs.append((dest_for(lid, it, False), it))
            pa_n = 0
            if pa:
                blob = json.dumps(pa, ensure_ascii=False)
                pa_n = sum(blob.count(h) for h in STEAM_HOSTS)
            total = cover_n + imgs_n + gal_n
            if total or pa_n:
                st = str(r.status)
                status_counts[st] = status_counts.get(st, 0) + 1
                rows.append({"id": lid, "status": st, "kind": str(r.kind), "title": r.title, "cover": cover_n, "imgs": imgs_n, "gal": gal_n, "pa": pa_n})
        out = {"listings_with_steam": len(rows), "refs_total": len(refs), "by_status": status_counts,
               "ids": [r["id"] for r in rows], "rows": rows,
               "sample_refs": refs[:3]}
        print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:3500])
        print("QUEUE_BEGIN")
        for p, u in refs:
            print(p + "\t" + u)
        print("QUEUE_END")
    finally:
        db.close()

main()
