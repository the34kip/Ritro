"""Reconcile approved listings' images with the regenerated gallery/steam files.

Modes via OPS_ARG_B64: dry (default) or apply.
- Reads the repo's gallery/steam directory (jsDelivr/GitHub API).
- For each approved listing with a steam appid / gallery/steam images: 
  images = [cover, gallery/steam/<appid>-1..N sorted, ...other kept images].
  Stale gallery/steam URLs (files no longer present) are dropped.
- Verifies the first gallery image dimensions for a sample.
"""
import base64, gzip, io, json, os, re, sys, urllib.request

sys.path.insert(0, "/app")

JS = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"
SHOT_RE = re.compile(r"/gallery/steam/(\d+)-(\d+)\.webp(?:\?|$)")
ART_RE = re.compile(r"/(?:heroes|logos|covers)/steam/|library[_-]?hero|(^|/)logo\.(png|webp)(\?|$)", re.I)


def arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    try:
        return (base64.b64decode(raw).decode("utf-8", "replace").strip() if raw else "dry")
    except Exception:
        return raw.strip() or "dry"


def repo_gallery_index():
    """{appid: [n, ...]} from the GitHub contents API for gallery/steam."""
    url = "https://api.github.com/repos/the34kip/ritro-images/contents/gallery/steam?ref=main"
    headers = {"User-Agent": "RitroHub/1.0 gallery-reconcile", "Accept": "application/vnd.github+json"}
    try:
        from app.services import github_images as gi
        tok = gi.token()
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
    except Exception:
        pass
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        items = json.loads(r.read().decode("utf-8"))
    out = {}
    for it in items or []:
        m = re.match(r"(\d+)-(\d+)\.webp$", str(it.get("name") or ""))
        if m:
            out.setdefault(int(m.group(1)), []).append(int(m.group(2)))
    return {k: sorted(set(v)) for k, v in out.items()}


def probe_dims(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "RitroHub/1.0 gallery-reconcile"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read(12 * 1024 * 1024)
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        return {"w": im.width, "h": im.height, "bytes": len(raw)}
    except Exception as exc:
        return {"err": type(exc).__name__, "code": getattr(exc, "code", 0)}


def main():
    mode = arg()
    from app.db.session import SessionLocal
    from app import models as M

    idx = repo_gallery_index()
    out = {"mode": mode, "repo_appids": len(idx), "repo_files": sum(len(v) for v in idx.values())}
    db = SessionLocal()
    changed = 0
    details = []
    try:
        rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()
        for row in rows:
            imgs = [str(x) for x in (row.images or []) if x]
            if not imgs:
                continue
            appid = int(row.steam_appid) if getattr(row, "steam_appid", None) else None
            if not appid:
                for u in imgs:
                    m = SHOT_RE.search(u)
                    if m:
                        appid = int(m.group(1)); break
            if not appid:
                continue
            nums = idx.get(appid, [])
            cover = imgs[0]
            others = []
            for u in imgs[1:]:
                if SHOT_RE.search(u) or ART_RE.search(u):
                    continue
                if u != cover and u not in others:
                    others.append(u)
            gallery = [f"{JS}/gallery/steam/{appid}-{n}.webp" for n in nums]
            new_imgs = [cover] + gallery + others
            if new_imgs != imgs:
                changed += 1
                details.append({"id": int(row.id), "appid": appid, "old": len(imgs), "new": len(new_imgs), "shots": len(gallery)})
                if mode == "apply":
                    row.images = new_imgs
                    gm = list(getattr(row, "gallery_media", None) or [])
                    keep_gm = []
                    for it in gm:
                        u = str((it or {}).get("url") or "") if isinstance(it, dict) else str(it)
                        m = SHOT_RE.search(u)
                        if m and int(m.group(2)) not in nums:
                            continue
                        keep_gm.append(it)
                    if keep_gm != gm:
                        row.gallery_media = keep_gm
        if mode == "apply" and changed:
            db.commit()
        out["changed"] = changed
        out["details_sample"] = details[:25]
        # verify first gallery shot dimensions for a sample after (or current) state
        db.expire_all()
        rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()
        picks = []
        for row in rows:
            imgs = [str(x) for x in (row.images or []) if x]
            if len(imgs) > 1 and SHOT_RE.search(imgs[1]):
                picks.append((int(row.id), int(row.steam_appid or 0), imgs[1]))
        out["listings_with_shot_first"] = len(picks)
        sample = picks[:4] + picks[4::max(1, len(picks)//5)][:5] if len(picks) > 9 else picks
        out["verify"] = [{"id": i, "appid": a, "url": u.split("/ritro-images@main/")[-1], **probe_dims(u)} for i, a, u in sample]
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("GALLERY_RECONCILE " + json.dumps(out, ensure_ascii=False, default=str)[:6000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
