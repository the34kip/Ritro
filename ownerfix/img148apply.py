import os, sys, json, base64, hashlib, re, urllib.request, urllib.parse, gzip
from urllib.parse import urlsplit, quote
sys.path.insert(0, "/app")

STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")
BASE = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"
IDS = [109] + list(range(148, 162))
JUNK_VERSIONS = {"اول", "دودی", "مجموعه", "Remastered"}
DEAD = {"https://cdn.cloudflare.steamstatic.com/steam/apps/4084710/logo.png"}

def _arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()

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

def probe(url):
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "RitroHub/1.0 (verify)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                st = int(getattr(r, "status", 200) or 200)
                ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if method == "GET":
                    r.read(16)
            if method == "HEAD" and st in (403, 405, 501):
                continue
            return st, ct
        except Exception as exc:
            code = getattr(exc, "code", None)
            if method == "HEAD" and code in (403, 405, 501):
                continue
            return (int(code) if code else 0), "err:" + type(exc).__name__
    return 0, "err"

def remote_for(rel):
    q = quote(rel, safe="/")
    for base, label in ((BASE, "jsdelivr"), (RAW, "raw")):
        url = f"{base}/{q}"
        st, ct = probe(url)
        if st == 200 and ct.startswith("image/"):
            return url, label
    return None

def rewrite_value(val, mapping):
    if isinstance(val, str):
        if val in mapping:
            return mapping[val], 1
        return val, 0
    if isinstance(val, list):
        total = 0
        out = []
        for item in val:
            new, n = rewrite_value(item, mapping)
            total += n
            out.append(new)
        return out, total
    if isinstance(val, dict):
        total = 0
        out = {}
        for k, v in val.items():
            new, n = rewrite_value(v, mapping)
            total += n
            out[k] = new
        return out, total
    return val, 0

def main():
    mode = _arg() or "dry"
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    out = {"mode": mode, "mapped": 0, "skipped": [], "via": {"jsdelivr": 0, "raw": 0},
           "listings_changed": 0, "refs_changed": 0, "versions_cleared": [],
           "dropped_dead": 0, "remaining_steam": 0, "part_labels": {}}
    try:
        rows = {}
        urls = []
        for lid in IDS:
            r = db.get(M.DownloadListing, lid)
            if not r:
                continue
            rows[lid] = r
            seen = set()
            imgs = list(r.images or [])
            def add(u, cover=False):
                if not is_steam(u) or u in DEAD or u in seen:
                    return
                seen.add(u)
                urls.append((lid, u, cover))
            if imgs:
                add(imgs[0], True)
                for u in imgs[1:]:
                    add(u, False)
            for it in list(r.gallery_media or []):
                if isinstance(it, dict):
                    add(it.get("url"), False)
                    add(it.get("thumbnail"), False)
                elif isinstance(it, str):
                    add(it, False)
            out["part_labels"][str(lid)] = [str((p or {}).get("label", ""))[:60] for p in (r.download_parts or [])]
        mapping = {}
        for lid, u, cover in urls:
            dest = dest_for(lid, u, cover)
            hit = remote_for(dest)
            if hit:
                mapping[u] = hit[0]
                out["mapped"] += 1
                out["via"][hit[1]] += 1
            else:
                out["skipped"].append(dest)
        for lid, r in rows.items():
            imgs, c1 = rewrite_value(list(r.images or []), mapping)
            gm, c2 = rewrite_value(list(r.gallery_media or []), mapping)
            dropped = 0
            clean_imgs = []
            for u in imgs:
                if u in DEAD:
                    dropped += 1
                    continue
                clean_imgs.append(u)
            clean_gm = []
            for it in gm:
                if isinstance(it, dict) and (it.get("url") in DEAD or it.get("thumbnail") in DEAD):
                    dropped += 1
                    continue
                if isinstance(it, str) and it in DEAD:
                    dropped += 1
                    continue
                clean_gm.append(it)
            imgs, gm = clean_imgs, clean_gm
            out["dropped_dead"] += dropped
            pa, c3 = rewrite_value(r.pro_appearance, mapping) if r.pro_appearance else (r.pro_appearance, 0)
            refs = c1 + c2 + c3
            if refs or dropped:
                out["listings_changed"] += 1
                out["refs_changed"] += refs
                if mode in ("apply", "apply+cleanup"):
                    r.images = imgs
                    r.gallery_media = gm
                    r.pro_appearance = pa
            if lid >= 148:
                v = (r.version or "").strip()
                if v in JUNK_VERSIONS:
                    out["versions_cleared"].append([lid, v])
                    if mode in ("apply", "apply+cleanup"):
                        r.version = ""
        if mode in ("apply", "apply+cleanup"):
            db.commit()
            out["committed"] = True
        remain = 0
        for lid in IDS:
            r = rows.get(lid)
            if not r:
                continue
            blob = json.dumps([r.images or [], r.gallery_media or [], r.pro_appearance or {}], ensure_ascii=False, default=str)
            if any(h in blob for h in STEAM_HOSTS):
                remain += 1
        out["remaining_steam"] = remain
        out["sample"] = {str(lid): {"version": rows[lid].version, "cover": (rows[lid].images or [""])[0][:120]} for lid in (109, 148, 156, 158, 160, 161) if lid in rows}
    finally:
        db.close()
    print("RESULT " + json.dumps({k: v for k, v in out.items() if k != "part_labels"}, ensure_ascii=False, default=str)[:3500])
    print("PARTS " + json.dumps(out.get("part_labels"), ensure_ascii=False)[:1500])

main()
