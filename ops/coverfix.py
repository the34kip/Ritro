import base64
import gzip
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/app")

JS = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"
UA = {"User-Agent": "Mozilla/5.0 (compatible; RitroHub/1.0 coverfix)"}
STEAM_HOT = ("steamstatic", "steamcdn", "steampowered", "steamcommunity")
GALLERY_RE = re.compile(r"/gallery/steam/(\d+)-(\d+)\.webp$")


def _arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def head(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            status = int(getattr(r, "status", 200) or 200)
            if status == 200 and ct.startswith("image/"):
                return True
            if status in (403, 405, 501):
                return None
            return False
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code in (403, 405, 501):
            return None
        return False


def get_ok(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            r.read(64)
            return int(getattr(r, "status", 200) or 200) == 200 and ct.startswith("image/")
    except Exception:
        return False


def ok_url(url):
    res = head(url)
    if res is None:
        return get_ok(url)
    return bool(res)


def purge_js(rel):
    try:
        req = urllib.request.Request(
            "https://purge.jsdelivr.net/gh/the34kip/ritro-images@main/" + rel, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            r.read(200)
    except Exception:
        pass


def is_steam_hot(url):
    s = str(url or "")
    return s.startswith("http") and any(h in s.lower() for h in STEAM_HOT)


def main():
    mode = _arg() or "apply"
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    try:
        rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()
        appids = sorted({int(r.steam_appid) for r in rows if r.steam_appid})

        # Probe which repo assets exist (jsDelivr first, raw + purge as fallback)
        rels = []
        for a in appids:
            rels.append("covers/steam/%d.webp" % a)
            rels.append("heroes/steam/%d.webp" % a)
            rels.append("logos/steam/%d.png" % a)
            for i in range(1, 7):
                rels.append("gallery/steam/%d-%d.webp" % (a, i))

        def exists(rel):
            if ok_url(JS + "/" + rel):
                return True
            if ok_url(RAW + "/" + rel):
                purge_js(rel)
                time.sleep(2)
                return ok_url(JS + "/" + rel)
            return False

        with ThreadPoolExecutor(max_workers=16) as ex:
            have = dict(zip(rels, ex.map(exists, rels)))

        out = {"mode": mode, "approved": len(rows), "appids": len(appids)}
        out["assets"] = {
            "covers_ok": sum(1 for a in appids if have.get("covers/steam/%d.webp" % a)),
            "heroes_ok": sum(1 for a in appids if have.get("heroes/steam/%d.webp" % a)),
            "logos_ok": sum(1 for a in appids if have.get("logos/steam/%d.png" % a)),
            "missing_covers": [a for a in appids if not have.get("covers/steam/%d.webp" % a)],
            "missing_heroes": [a for a in appids if not have.get("heroes/steam/%d.webp" % a)],
            "missing_logos": [a for a in appids if not have.get("logos/steam/%d.png" % a)],
        }

        fixed = []
        cleaned = []
        missing_rows = []
        for row in rows:
            imgs = list(row.images or [])
            gm = list(row.gallery_media or [])
            appid = int(row.steam_appid) if row.steam_appid else None
            before = (list(imgs), json.dumps(gm, ensure_ascii=False, default=str))
            cover = ""
            if appid and have.get("covers/steam/%d.webp" % appid):
                cover = "%s/covers/steam/%d.webp" % (JS, appid)
            # keep a working cover when there is no repo cover
            if not cover:
                for u in imgs:
                    s = str(u)
                    if s and not is_steam_hot(s) and ok_url(s):
                        cover = s
                        break
            rest = []
            for u in imgs[1:]:
                s = str(u)
                if is_steam_hot(s):
                    if appid and "library_hero" in s and have.get("heroes/steam/%d.webp" % appid):
                        rest.append("%s/heroes/steam/%d.webp" % (JS, appid))
                    continue
                m = GALLERY_RE.search(s)
                if m:
                    rel = "gallery/steam/%s-%s.webp" % (m.group(1), m.group(2))
                    if not have.get(rel):
                        continue
                    rest.append("%s/%s" % (JS, rel))
                    continue
                if s and not ok_url(s):
                    continue
                if s:
                    rest.append(s)
            if appid:
                for i in range(1, 7):
                    rel = "gallery/steam/%d-%d.webp" % (appid, i)
                    if have.get(rel):
                        u = "%s/%s" % (JS, rel)
                        if u not in rest and u != cover:
                            rest.append(u)
            # clean gallery_media: drop hotlinked steam entries, keep anything else
            new_gm = []
            for item in gm:
                u = str((item or {}).get("url") or "") if isinstance(item, dict) else ""
                if is_steam_hot(u):
                    continue
                new_gm.append(item)
            new_imgs = ([cover] if cover else []) + rest
            if new_imgs != before[0] or json.dumps(new_gm, ensure_ascii=False, default=str) != before[1]:
                if new_imgs and new_imgs[0] != (imgs[0] if imgs else ""):
                    fixed.append({"id": int(row.id), "kind": row.kind, "appid": appid,
                                  "cover": new_imgs[0]})
                if any(is_steam_hot(x) for x in imgs) or any(is_steam_hot(x.get("url") if isinstance(x, dict) else "") for x in gm):
                    cleaned.append(int(row.id))
                if mode == "apply":
                    row.images = new_imgs
                    row.gallery_media = new_gm
            if not new_imgs or not ok_url(str(new_imgs[0])):
                missing_rows.append({"id": int(row.id), "kind": row.kind, "appid": appid,
                                     "cover": (str(new_imgs[0]) if new_imgs else "")[:120]})
        if mode == "apply":
            db.commit()
        out["covers_fixed"] = len(fixed)
        out["fixed_sample"] = fixed[:30]
        out["hotlink_rows_cleaned"] = cleaned
        out["covers_bad_rows"] = missing_rows

        # verify: probe final covers of approved games (and localizations)
        final = []
        for row in rows:
            imgs = list(row.images or [])
            final.append((int(row.id), str(row.kind), str(imgs[0] if imgs else ""), int(row.steam_appid) if row.steam_appid else None))
        with ThreadPoolExecutor(max_workers=16) as ex:
            verdicts = list(ex.map(lambda t: ok_url(t[2]) if t[2] else False, final))
        games = [t for t, v in zip(final, verdicts) if t[1] in ("game", "featured")]
        games_ok = [t for t, v in zip(final, verdicts) if t[1] in ("game", "featured") and v]
        all_ok = [t for t, v in zip(final, verdicts) if v]
        bad = [{"id": t[0], "kind": t[1], "appid": t[3], "cover": t[2][:120]} for t, v in zip(final, verdicts) if not v]
        out["verify"] = {
            "approved_games": len(games),
            "game_covers_200": len(games_ok),
            "approved_all": len(final),
            "all_covers_200": len(all_ok),
            "still_missing": bad,
        }
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str)
    print("COVERFIX " + raw[:12000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw.encode(), 9)).decode())


main()
