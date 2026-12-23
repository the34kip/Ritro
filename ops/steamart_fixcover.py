import json, sys
sys.path.insert(0, "/app")
CDN = "https://shared.steamstatic.com/store_item_assets/steam/apps/%s/"
from app.db.session import SessionLocal
from app import models as M
db = SessionLocal()
changed = 0; fixed = []
try:
    rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all() if r.steam_appid]
    for r in rows:
        aid = str(int(r.steam_appid))
        imgs = list(r.images or [])
        if imgs and str(imgs[0]).startswith("https://shared.steamstatic.com"):
            continue
        cover = CDN % aid + "capsule_616x353.jpg"
        direct_shots = [u for u in imgs[1:] if str(u).startswith("https://shared.steamstatic.com")]
        r.images = [cover] + direct_shots
        gm = [it for it in (r.gallery_media or []) if isinstance(it, dict) and not any(h in str(it.get("url") or "").lower() for h in ("steamstatic", "steamcdn", "steampowered", "ritro-images", "/gallery/steam/"))]
        if gm != list(r.gallery_media or []):
            r.gallery_media = gm
        changed += 1
        fixed.append({"id": int(r.id), "appid": int(aid), "title": r.title, "cover": cover})
    if changed:
        db.commit()
    direct = sum(1 for r in rows if (r.images or [""])[0].startswith("https://shared.steamstatic.com"))
    print("STEAMART_FIXCOVER " + json.dumps({"approved_rows": len(rows), "changed": changed, "direct_cover_rows": direct, "sample": fixed[:10]}, ensure_ascii=False), flush=True)
finally:
    db.close()
