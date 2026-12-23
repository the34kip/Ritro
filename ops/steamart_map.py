"""Steam art type audit + fill for all approved listings with a steam_appid.

Runs inside ritro1-api-1 (ops-one workflow). Fetches Steam's current store_item_assets
and appdetails for every approved appid and stores each art type in its own folder in
the34kip/ritro-images (one commit for all files):
  covers/steam/<id>.webp      library_600x900 (2:3 portrait)
  capsules/steam/<id>.webp    library_capsule (1232x706 big horizontal)
  headers/steam/<id>.webp     store header (460x215 small horizontal)
  heroes/steam/<id>.webp      library_hero
  logos/steam/<id>.webp/.png  transparent game logo
  logotypes/steam/<id>.webp   wordmark (when Steam offers one)
  gallery/steam/<id>-N.webp   screenshots (up to 6)
Then rewrites each listing: images = [cover] + screenshots only (no hero/logo/cover in
gallery), gallery_media drops Steam hotlinks. Verifies every final URL (jsDelivr/raw).
Mode arg: "audit" (no writes) or "apply" (default).
"""
import base64, gzip, io, json, os, re, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/app")
MODE = "apply"
_raw = os.environ.get("OPS_ARG_B64", "")
if _raw:
    try:
        MODE = base64.b64decode(_raw).decode("utf-8", "replace").strip() or "apply"
    except Exception:
        MODE = _raw.strip() or "apply"
elif len(sys.argv) > 1:
    MODE = (sys.argv[1] or "apply").strip()
APPLY = MODE != "audit"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
SHARED = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{a}/{n}"
CF = "https://cdn.cloudflare.steamstatic.com/steam/apps/{a}/{n}"
JS = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
RAW = "https://raw.githubusercontent.com/the34kip/ritro-images/main"


def http(url, timeout=18, limit=30 * 1024 * 1024):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(limit), (r.headers.get("Content-Type") or "").lower(), int(getattr(r, "status", 200) or 200)
    except Exception as exc:
        return b"", "err:" + type(exc).__name__, int(getattr(exc, "code", 0) or 0)


def webp(raw, max_w=0, keep_alpha=False, quality=86):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(raw)); im.load()
        if keep_alpha and (im.mode in ("RGBA", "LA", "P")):
            im = im.convert("RGBA")
        else:
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA"); bg = Image.new("RGB", im.size, (0, 0, 0)); bg.paste(im, mask=im.split()[-1]); im = bg
            else:
                im = im.convert("RGB")
        if max_w and im.width > max_w:
            im = im.resize((max_w, max(1, round(im.height * max_w / im.width))), Image.LANCZOS)
        out = io.BytesIO(); im.save(out, "WEBP", quality=quality, method=4)
        return out.getvalue(), im.size
    except Exception:
        return b"", None


def dimensions(raw):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(raw)); return im.size
    except Exception:
        return None


def walk_urls(node, out, key=""):
    if isinstance(node, dict):
        for k, v in node.items():
            walk_urls(v, out, str(k).lower())
    elif isinstance(node, list):
        for v in node:
            walk_urls(v, out, key)
    elif isinstance(node, str) and node.startswith("http") and ("steamstatic" in node or "steampowered" in node or "steamcdn" in node):
        out.append((key, node))


def pick(urls, *needles):
    for key, url in urls:
        low = url.lower()
        if any(n in low for n in needles):
            return url
    return ""


def build_art(appid, assets_json, details):
    urls = []
    walk_urls(assets_json, urls)
    for shot in (details.get("screenshots") or []):
        if isinstance(shot, dict) and shot.get("path_full"):
            urls.append(("screenshot", str(shot["path_full"])))
    s = SHARED; c = CF; a = int(appid)
    return {
        "cover": [s.format(a=a, n="library_600x900_2x.jpg"), s.format(a=a, n="library_600x900.jpg"), c.format(a=a, n="library_600x900.jpg"), pick(urls, "library_600x900_2x", "library_600x900")],
        "capsule": [s.format(a=a, n="library_capsule_2x.jpg"), s.format(a=a, n="library_capsule.jpg"), pick(urls, "library_capsule_2x", "library_capsule"), str(details.get("capsule_imagev5") or "")],
        "header": [s.format(a=a, n="header.jpg"), c.format(a=a, n="header.jpg"), pick(urls, "/header.jpg", "header"), str(details.get("header_image") or ""), str(details.get("capsule_image") or "")],
        "hero": [s.format(a=a, n="library_hero_2x.jpg"), s.format(a=a, n="library_hero.jpg"), c.format(a=a, n="library_hero.jpg"), pick(urls, "library_hero_2x", "library_hero")],
        "logo": [pick(urls, "/logo.png", "logo_2x.png"), s.format(a=a, n="logo.png"), c.format(a=a, n="logo.png")],
        "logotype": [pick(urls, "logotype", "wordmark")],
        "gallery": [u for k, u in urls if "screenshot" in k or "/ss_" in u.lower()],
    }


def fetch_first(cands):
    seen = set()
    for u in cands:
        if not u or u in seen: continue
        seen.add(u)
        if not u.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            continue
        raw, ct, st = http(u)
        if raw and (ct.startswith("image/") or (not ct.startswith("err") and len(raw) > 500)):
            return raw, u
    return b"", ""


def gh(method, path, payload=None, tok=""):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        data=(json.dumps(payload).encode() if payload is not None else None),
        headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "RitroHub/1.0 steamart"},
        method=method)
    with urllib.request.urlopen(req, timeout=40) as r:
        body = r.read()
        return json.loads(body.decode() or "{}")


def main():
    out = {"mode": MODE, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    from app.db.session import SessionLocal
    from app import models as M
    from app.services import github_images

    db = SessionLocal()
    rows = []
    try:
        rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()]
        games = [r for r in rows if r.steam_appid]
        out["approved"] = len(rows)
        out["approved_with_appid"] = len(games)
        appids = sorted({int(r.steam_appid) for r in games})
        out["unique_appids"] = len(appids)

        # existing repo files per type (jsDelivr/raw HEAD probe)
        def exists(url):
            raw, ct, st = http(url, timeout=12, limit=64)
            return st == 200 and not ct.startswith("err")

        files = {}   # rel -> bytes
        stats = {k: {"ok": 0, "uploaded": 0, "missing": [], "wrong": 0} for k in ("cover", "capsule", "header", "hero", "logo", "logotype", "gallery")}
        shots_by = {}
        names = {}
        mismatch = []
        for idx, appid in enumerate(appids):
            assets_json, _, _ = http("https://store.steampowered.com/api/store_item_assets?appids=%d&cc=us&l=en" % appid, limit=4 * 1024 * 1024)
            try:
                assets_json = json.loads(assets_json.decode("utf-8", "replace"))
            except Exception:
                assets_json = {}
            det_raw, _, _ = http("https://store.steampowered.com/api/appdetails?appids=%d&cc=us&l=english" % appid, limit=4 * 1024 * 1024)
            try:
                det_payload = json.loads(det_raw.decode("utf-8", "replace"))
                details = (det_payload.get(str(appid)) or {}).get("data") or {}
            except Exception:
                details = {}
            names[str(appid)] = str(details.get("name") or "")
            art = build_art(appid, assets_json, details)
            for r in games:
                if int(r.steam_appid) == appid and details.get("name"):
                    ln = re.sub(r"[^0-9a-z\u0600-\u06FF]+", " ", str(r.title or "").lower()).strip()
                    sn = re.sub(r"[^0-9a-z\u0600-\u06FF]+", " ", str(details.get("name") or "").lower()).strip()
                    if ln and sn and ln not in sn and sn not in ln:
                        mismatch.append({"id": int(r.id), "title": r.title, "steam": details.get("name")})
            # cover / capsule / header / hero
            spec = {
                "cover": ("covers/steam/%d.webp" % appid, 1200, "webp"),
                "capsule": ("capsules/steam/%d.webp" % appid, 1232, "webp"),
                "header": ("headers/steam/%d.webp" % appid, 0, "webp"),
                "hero": ("heroes/steam/%d.webp" % appid, 1920, "webp"),
            }
            for kind, (rel, mw, _fmt) in spec.items():
                cur_url = "%s/%s" % (RAW, rel)
                cur, cur_ct, cur_st = (http(cur_url, timeout=15, limit=200000) if exists("%s/%s" % (JS, rel)) or True else (b"", "err", 0))
                dims = dimensions(cur) if cur_st == 200 else None
                want_ar = {"cover": 2 / 3, "capsule": 1232 / 706, "header": 460 / 215, "hero": 16 / 9}.get(kind, 1)
                wrong = False
                if kind == "cover" and dims and abs((dims[0] / dims[1]) - want_ar) > 0.12:
                    wrong = True
                if kind == "capsule" and dims and abs((dims[0] / dims[1]) - want_ar) > 0.35:
                    wrong = True
                if kind == "header" and dims and abs((dims[0] / dims[1]) - want_ar) > 0.25:
                    wrong = True
                if kind == "hero" and dims and dims[0] / dims[1] < 1.5:
                    wrong = True
                if cur_st == 200 and not wrong:
                    stats[kind]["ok"] += 1
                    continue
                if wrong:
                    stats[kind]["wrong"] += 1
                raw, src = fetch_first(art[kind])
                if not raw:
                    stats[kind]["missing"].append(appid)
                    continue
                data, _ = webp(raw, max_w=mw)
                if not data:
                    stats[kind]["missing"].append(appid)
                    continue
                files[rel] = data
                stats[kind]["uploaded"] += 1
            # logo (png + webp, alpha)
            for rel in ("logos/steam/%d.png" % appid, "logos/steam/%d.webp" % appid):
                if exists("%s/%s" % (JS, rel)):
                    stats["logo"]["ok"] += 1
                    break
            else:
                raw, src = fetch_first(art["logo"])
                if raw:
                    if src.lower().endswith(".png"):
                        files["logos/steam/%d.png" % appid] = raw
                    data, _ = webp(raw, max_w=0, keep_alpha=True)
                    if data:
                        files["logos/steam/%d.webp" % appid] = data
                        stats["logo"]["uploaded"] += 1
                else:
                    stats["logo"]["missing"].append(appid)
            # logotype (when Steam's asset set has one)
            lt_rel = "logotypes/steam/%d.webp" % appid
            if exists("%s/%s" % (JS, lt_rel)):
                stats["logotype"]["ok"] += 1
            else:
                raw, src = fetch_first(art["logotype"])
                if raw:
                    data, _ = webp(raw, max_w=0, keep_alpha=True)
                    if data:
                        files[lt_rel] = data
                        stats["logotype"]["uploaded"] += 1
                # absence is normal when Steam offers no logotype
            # gallery screenshots up to 6
            have = []
            for i in range(1, 7):
                rel = "gallery/steam/%d-%d.webp" % (appid, i)
                cur, ct, st = http("%s/%s" % (JS, rel), timeout=10, limit=64)
                if st == 200 and not ct.startswith("err"):
                    have.append(i)
            shots_by[appid] = have
            if not have:
                for i, su in enumerate(art["gallery"][:6], 1):
                    rel = "gallery/steam/%d-%d.webp" % (appid, i)
                    raw, src = fetch_first([su])
                    if not raw:
                        continue
                    data, _ = webp(raw, max_w=1280)
                    if data:
                        files[rel] = data
                        have.append(i)
                        stats["gallery"]["uploaded"] += 1
                    
            stats["cover"]["ok"] += (1 if ("covers/steam/%d.webp" % appid) not in files else 0) if False else 0
            if idx % 10 == 0:
                out["progress"] = "%d/%d" % (idx + 1, len(appids))

        out["art"] = {k: {"ok": v["ok"], "uploaded": v["uploaded"], "missing": v["missing"][:20], "wrong": v["wrong"]} for k, v in stats.items()}
        out["files_to_upload"] = len(files)
        out["name_mismatch"] = mismatch[:20]
        out["steam_names"] = names
        out["shots_by"] = shots_by

        # ---- commit all new/changed art files in ONE commit -------------------------------
        if APPLY and files and github_images.token():
            tok = github_images.token(); repo = github_images.repo(); branch = github_images.branch()
            ref = gh("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch), tok=tok)
            base_sha = ref["object"]["sha"]
            base_tree = gh("GET", "/repos/%s/git/commits/%s" % (repo, base_sha), tok=tok)["tree"]["sha"]
            tree = []
            for rel, data in sorted(files.items()):
                blob = gh("POST", "/repos/%s/git/blobs" % repo, {"content": base64.b64encode(data).decode(), "encoding": "base64"}, tok=tok)
                tree.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
            new_tree = gh("POST", "/repos/%s/git/trees" % repo, {"base_tree": base_tree, "tree": tree}, tok=tok)["sha"]
            commit = gh("POST", "/repos/%s/git/commits" % repo, {"message": "steamart: all Steam art types per appid (capsule/header/cover/hero/logo/logotype/gallery)", "tree": new_tree, "parents": [base_sha]}, tok=tok)["sha"]
            gh("PATCH", "/repos/%s/git/refs/heads/%s" % (repo, branch), {"sha": commit, "force": False}, tok=tok)
            out["committed"] = commit
        elif APPLY:
            out["commit_skipped"] = "no token" if not github_images.token() else "no files"

        # ---- DB cleanup: cover + screenshots only -----------------------------------------
        if APPLY and files:
            time.sleep(2)
        changed = 0
        for r in games:
            appid = int(r.steam_appid)
            cover = "%s/covers/steam/%d.webp" % (JS, appid)
            shots = ["%s/gallery/steam/%d-%d.webp" % (JS, appid, i) for i in shots_by.get(appid, [])]
            rest = [s for s in list(r.images or [])[1:] if s not in shots and not re.search(r"heroes/steam|logos/steam|covers/steam|capsules/steam|headers/steam|logotypes/steam", str(s)) and not re.search(r"library[_-]?hero|/logo\.(png|webp)|library_600x900|library_capsule", str(s))]
            # keep only screenshots in the gallery list for Steam games
            new_imgs = [cover] + shots
            gm = []
            for item in (r.gallery_media or []):
                u = str((item or {}).get("url") or "") if isinstance(item, dict) else ""
                if any(h in u.lower() for h in ("steamstatic", "steamcdn", "steampowered")):
                    continue
                if any(x in u.lower() for x in ("/covers/steam/", "/heroes/steam/", "/logos/steam/", "/capsules/steam/", "/headers/steam/")):
                    continue
                gm.append(item)
            if new_imgs != list(r.images or []) or gm != list(r.gallery_media or []):
                changed += 1
                if APPLY:
                    r.images = new_imgs
                    r.gallery_media = gm
        if APPLY and changed:
            db.commit()
        out["listings_db_changed"] = changed

        # ---- verify 200 on jsDelivr (raw fallback) ---------------------------------------
        def ok(u):
            rel = u.replace(JS + "/", "").replace(RAW + "/", "")
            for base in (RAW, JS):
                raw, ct, st = http("%s/%s" % (base, rel), timeout=12, limit=64)
                if st == 200 and ct.startswith("image/"):
                    return True
            return False
        checks = []
        for r in games:
            appid = int(r.steam_appid)
            checks.append("%s/covers/steam/%d.webp" % (JS, appid))
            for i in shots_by.get(appid, []):
                checks.append("%s/gallery/steam/%d-%d.webp" % (JS, appid, i))
        with ThreadPoolExecutor(max_workers=16) as ex:
            verdicts = list(ex.map(ok, checks))
        bad = [u for u, v in zip(checks, verdicts) if not v]
        out["verify"] = {"checked": len(checks), "ok": len(checks) - len(bad), "bad": bad[:30]}
        out["verify_types"] = {}
        for kind, rel in (("capsule", "capsules/steam/%d.webp"), ("header", "headers/steam/%d.webp"), ("hero", "heroes/steam/%d.webp"), ("logo", "logos/steam/%d.webp")):
            with ThreadPoolExecutor(max_workers=16) as ex:
                vs = list(ex.map(lambda a: ok("%s/%s" % (JS, rel % a)), appids))
            out["verify_types"][kind] = "%d/%d" % (sum(1 for v in vs if v), len(appids))
    except Exception as exc:
        out["error"] = "%s: %s" % (type(exc).__name__, str(exc)[:300])
    finally:
        db.close()
    raw = json.dumps(out, ensure_ascii=False, default=str)
    print("STEAMART " + raw[:20000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw.encode(), 9)).decode())


main()
