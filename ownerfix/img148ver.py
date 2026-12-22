import os, sys, json, urllib.request
from urllib.parse import urlsplit, quote
sys.path.insert(0, "/app")

IDS = [109] + list(range(148, 162))
JUNK = {"اول", "دودی", "مجموعه", "Remastered"}
BASE = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"

def probe(url):
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "RitroHub/1.0 (verify)"})
            with urllib.request.urlopen(req, timeout=15) as r:
                st = int(getattr(r, "status", 200) or 200)
                ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if method == "GET": r.read(16)
            if method == "HEAD" and st in (403, 405, 501):
                continue
            return st, ct
        except Exception:
            continue
    return 0, ""

def to_jdel(u):
    if isinstance(u, str) and u.startswith(RAW + "/"):
        rel = u[len(RAW) + 1:]
        j = f"{BASE}/{quote(rel, safe='/')}"
        st, ct = probe(j)
        if st == 200 and ct.startswith("image/"):
            return j
    return u

def walk(v):
    if isinstance(v, str):
        return to_jdel(v)
    if isinstance(v, list):
        return [walk(x) for x in v]
    if isinstance(v, dict):
        return {k: walk(x) for k, x in v.items()}
    return v

def main():
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    out = {"cleared": [], "body_fixed": [], "raw_fixed": 0}
    try:
        for lid in IDS:
            r = db.get(M.DownloadListing, lid)
            if not r: continue
            lv = (getattr(r, "latest_version", "") or "").strip()
            if lid >= 148 and lv in JUNK:
                out["cleared"].append([lid, "latest_version", lv]); r.latest_version = r.version or ""
            if lid >= 148:
                for fld in ("body", "description"):
                    t = getattr(r, fld) or ""
                    a = t
                    for j in JUNK:
                        t = t.replace("نسخه: " + j + "\n", "").replace("\nنسخه: " + j, "\n")
                    if t != a:
                        setattr(r, fld, t); out["body_fixed"].append([lid, fld])
            imgs = walk(list(r.images or []))
            gm = walk(list(r.gallery_media or []))
            before = json.dumps([list(r.images or []), list(r.gallery_media or [])], ensure_ascii=False)
            after = json.dumps([imgs, gm], ensure_ascii=False)
            if after != before:
                r.images = imgs; r.gallery_media = gm
                out["raw_fixed"] += sum(1 for x in before.split("\"") if False)
                out.setdefault("raw_listings", []).append(lid)
        db.commit()
        out["committed"] = True
        chk = []
        for lid in IDS:
            r = db.get(M.DownloadListing, lid)
            blob = json.dumps([r.images or [], r.gallery_media or []], ensure_ascii=False, default=str)
            chk.append([lid, (r.version or ""), (getattr(r, "latest_version", "") or ""), ("steamstatic" in blob or "steamcdn" in blob or "steampowered" in blob), blob.count("raw.githubusercontent.com")])
        out["check"] = chk
    finally:
        db.close()
    print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:3500])

main()
