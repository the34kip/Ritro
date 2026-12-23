import json, sys, urllib.request
sys.path.insert(0, "/app")
BAD = "https://shared.steamstatic.com/store_item_assets/steam/apps/%s/capsule_616x353.jpg"
UA = {"User-Agent": "Mozilla/5.0 RitroHub/1.0"}
def header_for(aid):
    try:
        req = urllib.request.Request("https://store.steampowered.com/api/appdetails?appids=%s&l=english" % aid, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
        d = (j.get(str(aid)) or {}).get("data") or {}
        return d.get("header_image") or ""
    except Exception:
        return ""
from app.db.session import SessionLocal
from app import models as M
db = SessionLocal()
changed = 0; fixed = []
try:
    rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all() if r.steam_appid]
    for r in rows:
        aid = str(int(r.steam_appid))
        imgs = list(r.images or [])
        if not imgs or str(imgs[0]).rstrip() != BAD % aid:
            continue
        h = header_for(aid)
        if h and "steamstatic.com" in h:
            r.images = [h] + imgs[1:]
            changed += 1
            fixed.append({"id": int(r.id), "appid": int(aid), "title": r.title, "cover": h})
    if changed:
        db.commit()
    direct = sum(1 for r in rows if (r.images or [""])[0].startswith("https://shared"))
    print("STEAMART_FIXCOVER2 " + json.dumps({"approved_rows": len(rows), "changed": changed, "direct_shared_rows": direct, "sample": fixed[:12]}, ensure_ascii=False), flush=True)
finally:
    db.close()
