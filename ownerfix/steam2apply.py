import os, sys, json, base64, hashlib, urllib.request
from urllib.parse import urlsplit, quote
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, "/app")

STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")
BASE = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"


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
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "RitroHub/1.0 (steam2apply)"})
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


def steam_refs_for(row):
    seen = set()
    imgs = list(row.images or [])
    if imgs and is_steam(imgs[0]):
        seen.add(imgs[0])
        yield imgs[0], True
    for u in imgs[1:]:
        if is_steam(u) and u not in seen:
            seen.add(u)
            yield u, False
    for it in list(row.gallery_media or []):
        vals = []
        if isinstance(it, dict):
            vals = [it.get("url"), it.get("thumbnail")]
        elif isinstance(it, str):
            vals = [it]
        for u in vals:
            if is_steam(u) and u not in seen:
                seen.add(u)
                yield u, False


def main():
    mode = _arg() or "dry"
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    out = {"mode": mode, "mapped": 0, "via": {"jsdelivr": 0, "raw": 0}, "unmapped": 0,
           "dead_dropped_refs": 0, "alive_unmirrored": 0, "listings_changed": 0,
           "refs_rewritten": 0, "refs_before": 0, "before_by_status": {},
           "after_listings_with_steam": 0, "after_refs": 0, "after_ids": [],
           "unmapped_dests": [], "alive_unmirrored_sample": [], "dead_sample": []}
    try:
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        per_listing = {}
        all_dests = {}
        for r in rows:
            refs = list(steam_refs_for(r))
            if not refs:
                continue
            lid = int(r.id)
            per_listing[lid] = refs
            st = str(r.status)
            out["before_by_status"][st] = out["before_by_status"].get(st, 0) + 1
            out["refs_before"] += len(refs)
            for u, cover in refs:
                if u not in all_dests:
                    all_dests[u] = (lid, dest_for(lid, u, cover))
        dest_names = sorted({d for _, d in all_dests.values()})
        remote_cache = {}

        def check_dest(d):
            return d, remote_for(d)

        with ThreadPoolExecutor(max_workers=12) as ex:
            for d, hit in ex.map(check_dest, dest_names):
                remote_cache[d] = hit

        mapping = {}
        for u, (lid, d) in all_dests.items():
            hit = remote_cache.get(d)
            if hit:
                mapping[u] = hit[0]
                out["mapped"] += 1
                out["via"][hit[1]] += 1
            else:
                out["unmapped"] += 1
                if len(out["unmapped_dests"]) < 40:
                    out["unmapped_dests"].append(d)
        unmapped_urls = [u for u in all_dests if u not in mapping]
        source_state = {}

        def check_src(u):
            return u, probe(u)

        with ThreadPoolExecutor(max_workers=12) as ex:
            for u, (st, ct) in ex.map(check_src, unmapped_urls):
                source_state[u] = (st, ct)

        dead = set()
        for u in unmapped_urls:
            st, ct = source_state[u]
            if st == 200 and str(ct).startswith("image/"):
                out["alive_unmirrored"] += 1
                if len(out["alive_unmirrored_sample"]) < 20:
                    out["alive_unmirrored_sample"].append([all_dests[u][0], u[:140]])
            else:
                dead.add(u)
                if len(out["dead_sample"]) < 20:
                    out["dead_sample"].append([all_dests[u][0], st, u[:120]])

        for lid, refs in per_listing.items():
            r = db.get(M.DownloadListing, lid)
            if not r:
                continue
            rewritten = 0
            dropped = 0
            new_imgs = []
            for u in list(r.images or []):
                if is_steam(u):
                    if u in mapping:
                        new_imgs.append(mapping[u]); rewritten += 1
                    else:
                        dropped += 1
                else:
                    new_imgs.append(u)
            new_gm = []
            for it in list(r.gallery_media or []):
                if isinstance(it, dict):
                    d = dict(it)
                    u = d.get("url")
                    t = d.get("thumbnail")
                    drop_item = False
                    if is_steam(u):
                        if u in mapping:
                            d["url"] = mapping[u]; rewritten += 1
                        else:
                            drop_item = True; dropped += 1
                    if not drop_item and is_steam(t):
                        if t in mapping:
                            d["thumbnail"] = mapping[t]; rewritten += 1
                        else:
                            d["thumbnail"] = ""; dropped += 1
                    if drop_item:
                        continue
                    new_gm.append(d)
                elif isinstance(it, str) and is_steam(it):
                    if it in mapping:
                        new_gm.append(mapping[it]); rewritten += 1
                    else:
                        dropped += 1
                else:
                    new_gm.append(it)
            def rw_pa(v):
                nonlocal rewritten, dropped
                if isinstance(v, str) and is_steam(v):
                    if v in mapping:
                        rewritten += 1
                        return mapping[v]
                    dropped += 1
                    return ""
                if isinstance(v, list):
                    return [rw_pa(x) for x in v]
                if isinstance(v, dict):
                    return {k: rw_pa(x) for k, x in v.items()}
                return v
            new_pa = rw_pa(r.pro_appearance) if r.pro_appearance else r.pro_appearance
            if rewritten or dropped:
                out["listings_changed"] += 1
                out["refs_rewritten"] += rewritten
                out["dead_dropped_refs"] += dropped
                if mode in ("apply", "apply+cleanup"):
                    r.images = new_imgs
                    r.gallery_media = new_gm
                    r.pro_appearance = new_pa
        if mode in ("apply", "apply+cleanup"):
            db.commit()
            db.expire_all()
        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        after_ids = []
        after_refs = 0
        for r in rows:
            blob = json.dumps([r.images or [], r.gallery_media or [], r.pro_appearance or {}], ensure_ascii=False, default=str)
            n = sum(blob.count(h) for h in STEAM_HOSTS)
            if n:
                after_ids.append(int(r.id))
                after_refs += n
        out["after_listings_with_steam"] = len(after_ids)
        out["after_refs"] = after_refs
        out["after_ids"] = after_ids[:40]
    finally:
        db.close()
    print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:6000])


main()
