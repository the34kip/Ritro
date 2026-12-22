import sys, json, gzip, base64, urllib.request, urllib.error, socket
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

UA = {"User-Agent": "Mozilla/5.0 (compatible; RitroHub/1.0)"}


def load_snapshot(db):
    row = db.get(M.AppSetting, "r42_snapshot_v1")
    raw = gzip.decompress(base64.b64decode(row.value))
    return json.loads(raw.decode("utf-8"))


def probe(url, timeout=10):
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return False, "not_http"
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return (200 <= r.status < 400), "head:%s" % r.status
    except urllib.error.HTTPError as e:
        if e.code in (403, 405, 501):
            try:
                req = urllib.request.Request(url, headers=dict(UA, Range="bytes=0-0"))
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return (200 <= r.status < 400), "get:%s" % r.status
            except Exception as exc2:
                return False, "get_err:" + type(exc2).__name__
        return (e.code < 400), "head:%s" % e.code
    except Exception as exc:
        return False, "err:" + type(exc).__name__


db = SessionLocal()
try:
    snap = load_snapshot(db)
    eds = snap.get("editions") or {}
    listings = snap["listings"]

    def parts_of(row):
        out = []
        for p in (row.get("download_parts") or []):
            u = (p or {}).get("url")
            if u:
                out.append(u)
        for e in eds.get(str(row["id"]), []):
            for p in (e.get("download_parts") or []):
                u = (p or {}).get("url")
                if u:
                    out.append(u)
        return out

    targets = [r for r in listings if r["status"] == "approved"]

    def check(row):
        urls = parts_of(row)
        if not urls:
            return str(row["id"]), {"ok": False, "reason": "no_parts", "tried": 0}
        err = ""
        for i, u in enumerate(urls):
            ok, why = probe(u)
            if ok:
                return str(row["id"]), {"ok": True, "url": u, "tried": i + 1}
            err = why
        return str(row["id"]), {"ok": False, "reason": err, "tried": len(urls)}

    res = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for lid, info in ex.map(check, targets):
            res[lid] = info

    db.merge(M.AppSetting(key="r42_health_v1", value=json.dumps(res)))
    db.commit()
    healthy = [k for k, v in res.items() if v.get("ok")]
    bad = [(k, v.get("reason"), v.get("tried")) for k, v in res.items() if not v.get("ok")]
    print("HEALTHY", len(healthy), "UNHEALTHY", len(bad))
    print("BAD", json.dumps(bad, ensure_ascii=False))
    ok, why = probe("https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/105600.webp")
    print("JSDELIVR", ok, why)
finally:
    db.close()
