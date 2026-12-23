import base64, json, os, re, sys, time, urllib.request
sys.path.insert(0, "/app")
JS = "https://cdn.jsdelivr.net/gh/the34kip/Ritro@main/ops/steamart_direct.json"
RAW = "https://raw.githubusercontent.com/the34kip/Ritro/main/ops/steamart_direct.json"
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
        import json as _j
        ap = get("https://api.github.com/repos/the34kip/Ritro/contents/ops/steamart_direct.json", timeout=15)
        cd = _j.loads(ap.decode("utf-8", "replace"))
        raw = base64.b64decode(cd["content"]).decode("utf-8", "replace").encode()
    except Exception:
        raw = b""
    raw = raw or get(RAW, timeout=15) or get(JS, timeout=15)
    if not raw:
        print("STEAMART_DB ERROR manifest_unreachable", flush=True); return
    man = json.loads(raw.decode("utf-8", "replace"))
    per = man.get("per_appid") or {}
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    changed = 0; updated = []
    try:
        rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all() if r.steam_appid]
        for r in rows:
            aid = str(int(r.steam_appid))
            d = per.get(aid)
            if not d or not d.get("cover"):
                continue
            cover = d["cover"]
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
                if r.images != new_imgs:
                    updated.append({"id": int(r.id), "appid": int(aid), "title": r.title})
                r.images = new_imgs
                r.gallery_media = gm
        if changed:
            db.commit()
        shown = {k: {"ok": v.get("ok"), "missing": v.get("missing")} for k, v in (man.get("stats") or {}).items()}
        missing = [int(r.steam_appid) for r in rows if str(int(r.steam_appid)) not in per]
        print("STEAMART_DB " + json.dumps({
            "approved_with_appid": len(rows),
            "missing_appids": sorted(set(missing)),
            "manifest_appids": len(per),
            "listings_changed": changed,
            "changed_sample": updated[:5],
            "stats": shown,
            "cdn": man.get("cdn"),
            "sample_urls": {k: (per.get("1017180") or {}).get(k) for k in ("cover", "capsule", "header", "hero", "logo")}
        }, ensure_ascii=False), flush=True)
    finally:
        db.close()

main()
