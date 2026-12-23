import base64, json, sys, urllib.request
sys.path.insert(0, "/app")
UA = {"User-Agent": "Mozilla/5.0 RitroHub/1.0"}
def get(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception:
        return b""
def main():
    raw = b""
    try:
        ap = get("https://api.github.com/repos/the34kip/Ritro/contents/ops/steamart_direct.json")
        raw = base64.b64decode(json.loads(ap.decode())["content"])
    except Exception:
        raw = b""
    raw = raw or get("https://raw.githubusercontent.com/the34kip/Ritro/main/ops/steamart_direct.json")
    man = json.loads(raw.decode("utf-8", "replace"))
    per = man.get("per_appid") or {}
    CDN = "https://shared.steamstatic.com/store_item_assets/steam/apps/%s/"
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    changed = 0; fixed = []
    try:
        rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all() if r.steam_appid]
        for r in rows:
            aid = str(int(r.steam_appid)); d = per.get(aid)
            if not d:
                continue
            cover = d.get("cover") or ""
            if not cover or not str(cover).startswith("https://shared.steamstatic.com"):
                cover = CDN % aid + "capsule_616x353.jpg"
            shots = [u for u in (d.get("gallery") or []) if u]
            new_imgs = [cover] + shots
            gm = []
            for item in (r.gallery_media or []):
                u = str((item or {}).get("url") or "") if isinstance(item, dict) else ""
                ul = u.lower()
                if any(h in ul for h in ("steamstatic", "steamcdn", "steampowered", "ritro-images", "/covers/steam/", "/heroes/steam/", "/logos/steam/", "/capsules/steam/", "/headers/steam/", "/gallery/steam/", "/logotypes/steam/")):
                    continue
                gm.append(item)
            if new_imgs != list(r.images or []) or gm != list(r.gallery_media or []):
                changed += 1
                fixed.append({"id": int(r.id), "appid": int(aid), "title": r.title, "cover": cover})
                r.images = new_imgs; r.gallery_media = gm
        if changed:
            db.commit()
        direct = sum(1 for r in rows if (r.images or [""])[0].startswith("https://shared.steamstatic.com"))
        print("STEAMART_FALLBACK " + json.dumps({"approved_rows": len(rows), "changed": changed, "direct_cover_rows": direct, "sample": fixed[:8], "manifest_appids": len(per)}, ensure_ascii=False), flush=True)
    finally:
        db.close()
main()
