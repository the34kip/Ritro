import os, sys, json, hashlib, base64
from urllib.parse import urlsplit
from urllib import request as urlrequest, error as urlerror
sys.path.insert(0, "/app")

STEAM_HOSTS = ("steamstatic", "steamcdn", "steampowered")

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

def token():
    v = os.environ.get("GITHUB_IMAGES_TOKEN", "")
    if v:
        return v.strip()
    try:
        from app.core.config import settings
        for attr in ("github_images_token", "github_api_token"):
            v = getattr(settings, attr, "") or ""
            if str(v).strip():
                return str(v).strip()
    except Exception:
        pass
    return ""

def main():
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    items = []
    per = {}
    try:
        for lid in [109] + list(range(148, 162)):
            r = db.get(M.DownloadListing, lid)
            if not r:
                continue
            seen = set()
            def add(u, cover=False):
                if not is_steam(u) or u in seen:
                    return
                seen.add(u)
                items.append((dest_for(lid, u, cover), u))
            imgs = list(r.images or [])
            if imgs:
                add(imgs[0], True)
                for u in imgs[1:]:
                    add(u, False)
            for item in list(r.gallery_media or []):
                if isinstance(item, dict):
                    add(item.get("url"), False)
                    add(item.get("thumbnail"), False)
                elif isinstance(item, str):
                    add(item, False)
            per[lid] = len(seen)
    finally:
        db.close()
    text = "\n".join(f"{p}\t{u}" for p, u in items) + "\n"
    out = {"items": len(items), "unique_urls": len(set(u for _, u in items)), "per": per,
           "sample": items[:2], "token_present": bool(token()), "queued": False}
    tok = token()
    if tok:
        api = "https://api.github.com/repos/the34kip/ritro-images/contents/pending_items.txt"
        headers = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                   "User-Agent": "RitroHub/1.0 (img148 queue)"}
        sha = None
        try:
            req = urlrequest.Request(api + "?ref=main", headers=headers)
            with urlrequest.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
            sha = data.get("sha")
        except urlerror.HTTPError as exc:
            if exc.code != 404:
                out["get_err"] = f"HTTP {exc.code}"
        except Exception as exc:
            out["get_err"] = type(exc).__name__
        if "get_err" not in out:
            payload = {"message": "images: queue steam covers+gallery for listings 148-161 and 109",
                       "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
                       "branch": "main"}
            if sha:
                payload["sha"] = sha
            try:
                req = urlrequest.Request(api, data=json.dumps(payload).encode("utf-8"),
                                         headers={**headers, "Content-Type": "application/json"}, method="PUT")
                with urlrequest.urlopen(req, timeout=30) as resp:
                    resp.read()
                out["queued"] = True
            except urlerror.HTTPError as exc:
                out["put_err"] = f"HTTP {exc.code}: {exc.read()[:200].decode('utf-8', 'replace')}"
            except Exception as exc:
                out["put_err"] = type(exc).__name__
    print("RESULT " + json.dumps(out, ensure_ascii=False))
    if not out["queued"]:
        print("ITEMS_BEGIN")
        print(text)
        print("ITEMS_END")

main()
