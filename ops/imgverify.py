import sys, os, json, gzip, base64, urllib.request
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, "/app")

STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")


def probe(url):
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "RitroHub/1.0 (verify)"})
            with urllib.request.urlopen(req, timeout=25) as r:
                st = int(getattr(r, "status", 200) or 200)
                ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if method == "GET":
                    r.read(32)
            if method == "HEAD" and st in (403, 405, 501):
                continue
            return [st, ct]
        except Exception as exc:
            code = getattr(exc, "code", None)
            if method == "HEAD" and code in (403, 405, 501):
                continue
            return [int(code) if code else 0, "err:" + type(exc).__name__]
    return [0, "err"]


def main():
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    out = {}
    try:
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        out["listings_total"] = len(rows)
        st_counts = {}
        host_counts = {}
        steam_rem = []
        local_rem = []
        approved_with_img = []
        for r in rows:
            status = str(r.status)
            st_counts[status] = st_counts.get(status, 0) + 1
            imgs = list(r.images or [])
            first = str(imgs[0]).strip() if imgs else ""
            host = urlsplit(first).netloc.lower() if first.startswith("http") else ("" if not first else "relative")
            host_counts[host or "(none)"] = host_counts.get(host or "(none)", 0) + 1
            if first.startswith("/data/uploads/"):
                local_rem.append({"id": r.id, "slug": r.slug, "cover": first[:160]})
            elif any(h in host for h in STEAM_HOSTS):
                steam_rem.append({"id": r.id, "slug": r.slug, "url": first[:200]})
            if status == "approved" and first:
                approved_with_img.append((r, first))
        out["status_counts"] = st_counts
        out["cover_hosts"] = host_counts
        out["remaining_steam"] = steam_rem
        out["remaining_local"] = local_rem
        out["approved_with_image"] = len(approved_with_img)
        n = len(approved_with_img)
        if n <= 10:
            picks = approved_with_img
        else:
            idxs = sorted(set(int(round(i * (n - 1) / 9)) for i in range(10)))
            picks = [approved_with_img[i] for i in idxs]
        samples = []
        ok = 0
        for r, url in picks:
            st, ct = probe(url)
            good = st == 200 and ct.startswith("image/")
            if good:
                ok += 1
            samples.append({"id": r.id, "slug": r.slug, "status": str(r.status), "url": url[:180], "status_code": st, "content_type": ct, "ok": good})
        out["sample_size"] = len(samples)
        out["sample_ok"] = ok
        out["samples"] = samples
        front = Path(os.getenv("FRONTEND_DIR") or "/app/site")
        up = front / "data" / "uploads"
        sub = {}
        try:
            for d in sorted(up.iterdir()):
                if d.is_dir():
                    files = [f for f in d.rglob("*") if f.is_file()]
                    sub[d.name] = {"files": len(files), "bytes": sum(f.stat().st_size for f in files)}
        except Exception as exc:
            sub["err"] = repr(exc)
        out["uploads"] = sub
        out["drunken_local_exists"] = (front / "data/uploads/mirrored/f16f775edc994c967eae022c622e2cf4353c30e1a8d881555759d92069feb503.webp").is_file()
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


main()
