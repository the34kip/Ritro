"""Audit listing gallery images on the live API container (read-only)."""
import base64, gzip, io, json, sys, urllib.request
from collections import Counter
from urllib.parse import urlsplit

sys.path.insert(0, "/app")


def probe_dims(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "RitroHub/1.0 gallery-audit"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(12 * 1024 * 1024)
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(raw))
            return {"w": im.width, "h": im.height, "bytes": len(raw), "ok": True}
        except Exception:
            return {"bytes": len(raw), "ok": False, "err": "decode"}
    except Exception as exc:
        return {"ok": False, "err": type(exc).__name__, "code": getattr(exc, "code", 0)}


def main():
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    out = {}
    try:
        rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()
        out["approved"] = len(rows)
        out["kinds"] = dict(Counter(str(r.kind) for r in rows))
        games = [r for r in rows if str(r.kind) in ("game", "featured")]
        with_aid = [r for r in games if r.steam_appid]
        out["approved_games"] = len(games)
        out["approved_games_with_appid"] = len(with_aid)
        out["appids"] = sorted({int(r.steam_appid) for r in with_aid})
        pats = Counter()
        empty_gallery = 0
        for r in rows:
            imgs = list(r.images or [])
            if len(imgs) < 2:
                empty_gallery += 1
            first = str(imgs[1]) if len(imgs) > 1 else ""
            if not first:
                p = "(no gallery image)"
            elif "/heroes/steam/" in first:
                p = "heroes/steam"
            elif "/gallery/steam/" in first:
                p = "gallery/steam"
            elif "/covers/" in first:
                p = "covers"
            elif "/gallery/" in first:
                p = "gallery/*"
            elif "/logos/" in first:
                p = "logos"
            elif "steamstatic" in first or "steamcdn" in first or "steampowered" in first:
                p = "steam-hotlink"
            elif first.startswith("/data/uploads/"):
                p = "local-upload"
            else:
                p = "other:" + (urlsplit(first).netloc if first.startswith("http") else first[:20])
            pats[p] += 1
        out["first_gallery_patterns"] = dict(pats)
        out["listings_with_no_gallery"] = empty_gallery
        samples = []
        idxs = list(range(0, min(8, len(with_aid))))
        if len(with_aid) > 8:
            step = max(1, len(with_aid) // 8)
            idxs += list(range(8, len(with_aid), step))[:8]
        for i in sorted(set(idxs)):
            r = with_aid[i]
            imgs = list(r.images or [])
            samples.append({"id": int(r.id), "slug": r.slug, "appid": int(r.steam_appid),
                            "n_images": len(imgs), "images": [str(u)[:150] for u in imgs[:6]]})
        out["samples"] = samples
        out["gallery_media_with_steam"] = sum(
            1 for r in rows for it in (r.gallery_media or [])
            if isinstance(it, dict) and "steamstatic" in str(it.get("url") or "")
        )
        dims = []
        for s in samples[:6]:
            for u in s["images"][1:4]:
                if u.startswith("http"):
                    dims.append({"id": s["id"], "appid": s["appid"], "url": u[:140], **probe_dims(u)})
        out["dims"] = dims
        repo_dims = []
        for aid in out["appids"][:4]:
            for i in (1, 2):
                url = f"https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/gallery/steam/{aid}-{i}.webp"
                repo_dims.append({"appid": aid, "idx": i, **probe_dims(url)})
        out["repo_gallery_dims"] = repo_dims
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("GALLERY_AUDIT " + json.dumps(out, ensure_ascii=False, default=str)[:8000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
