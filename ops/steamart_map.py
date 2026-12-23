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
        raw, ct, st = http(u, timeout=8)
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
    from PIL import Image

    db = SessionLocal()
    try:
        rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()]
        games = [r for r in rows if r.steam_appid]
        out["approved"] = len(rows)
        out["approved_with_appid"] = len(games)
        appids = sorted({int(r.steam_appid) for r in games})
        out["unique_appids"] = len(appids)
        print("DB approved=%d with_appid=%d appids=%d" % (len(rows), len(games), len(appids)), flush=True)

        tok = github_images.token()
        repo = github_images.repo()
        branch = github_images.branch()
        existing = set()
        if tok:
            try:
                tr = gh("GET", "/repos/%s/git/trees/%s?recursive=1" % (repo, branch), tok=tok)
                existing = {x.get("path") for x in (tr.get("tree") or []) if x.get("type") == "blob"}
            except Exception as exc:
                print("TREE_ERR %s" % exc, flush=True)
        print("EXISTING %d paths" % len(existing), flush=True)

        def fetch_meta(appid):
            araw, _, _ = http("https://store.steampowered.com/api/store_item_assets?appids=%d&cc=us&l=en" % appid, timeout=15, limit=4 * 1024 * 1024)
            try:
                aj = json.loads(araw.decode("utf-8", "replace")) if araw else {}
            except Exception:
                aj = {}
            draw, _, _ = http("https://store.steampowered.com/api/appdetails?appids=%d&cc=us&l=english" % appid, timeout=15, limit=4 * 1024 * 1024)
            try:
                dp = json.loads(draw.decode("utf-8", "replace")) if draw else {}
                det = (dp.get(str(appid)) or {}).get("data") or {}
            except Exception:
                det = {}
            return appid, aj, det

        meta = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            for appid, aj, det in ex.map(fetch_meta, appids):
                meta[appid] = (aj, det)
                print("META %d %s" % (appid, str(det.get("name") or "")[:40]), flush=True)

        def phash(raw):
            try:
                im = Image.open(io.BytesIO(raw))
                if im.mode in ("RGBA", "LA", "P"):
                    im = im.convert("RGBA")
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    bg.paste(im, mask=im.split()[-1])
                    im = bg
                else:
                    im = im.convert("RGB")
                g = im.convert("L").resize((17, 16), Image.LANCZOS)
                px = list(g.getdata())
                bits = 0
                for y in range(16):
                    row = px[y * 17:(y + 1) * 17]
                    for x in range(16):
                        bits = (bits << 1) | (1 if row[x] > row[x + 1] else 0)
                return bits
            except Exception:
                return None

        def same_img(old, new):
            a = phash(old); b = phash(new)
            if a is None or b is None:
                return old == new
            return bin(a ^ b).count("1") <= 10

        def old_bytes(rel):
            if rel not in existing:
                return b""
            for base in (JS, RAW):
                raw, ct, st = http("%s/%s" % (base, rel), timeout=7, limit=8 * 1024 * 1024)
                if st == 200 and raw:
                    return raw
            return b""

        def process_appid(appid):
            aj, det = meta.get(appid, ({}, {}))
            art = build_art(appid, aj, det)
            files = {}
            st = {k: {"ok": 0, "wrong": 0, "missing": 0} for k in ("cover", "capsule", "header", "hero", "logo", "logotype", "gallery")}
            spec = {
                "cover": ("covers/steam/%d.webp" % appid, 1200, False),
                "capsule": ("capsules/steam/%d.webp" % appid, 1232, False),
                "header": ("headers/steam/%d.webp" % appid, 0, False),
                "hero": ("heroes/steam/%d.webp" % appid, 1920, False),
            }
            for kind, (rel, mw, alpha) in spec.items():
                raw, src = fetch_first(art[kind])
                if not raw:
                    st[kind]["missing"] += 1; continue
                data, _ = webp(raw, max_w=mw, keep_alpha=alpha)
                if not data:
                    st[kind]["missing"] += 1; continue
                if rel in existing:
                    o = old_bytes(rel)
                    if o and same_img(o, data):
                        st[kind]["ok"] += 1; continue
                    st[kind]["wrong"] += 1
                else:
                    st[kind]["missing"] += 1
                files[rel] = data

            rel_png = "logos/steam/%d.png" % appid
            rel_webp = "logos/steam/%d.webp" % appid
            lraw, lsrc = fetch_first(art["logo"])
            if lraw:
                lpng = lraw if lsrc.lower().endswith(".png") else webp(lraw, keep_alpha=True)[0]
                lwebp = webp(lraw, keep_alpha=True)[0]
                op = old_bytes(rel_png); ow = old_bytes(rel_webp)
                if op and lpng and same_img(op, lpng):
                    st["logo"]["ok"] += 1
                elif ow and lwebp and same_img(ow, lwebp):
                    st["logo"]["ok"] += 1
                elif op or ow:
                    st["logo"]["wrong"] += 1
                else:
                    st["logo"]["missing"] += 1
                for rel, data, old in ((rel_png, lpng, op), (rel_webp, lwebp, ow)):
                    if not data:
                        continue
                    if rel in existing and old and same_img(old, data):
                        continue
                    files[rel] = data
            else:
                st["logo"]["missing"] += 1

            lt_rel = "logotypes/steam/%d.webp" % appid
            ltraw, _ = fetch_first(art["logotype"])
            if ltraw:
                data, _ = webp(ltraw, keep_alpha=True)
                if data:
                    if lt_rel in existing:
                        o = old_bytes(lt_rel)
                        if o and same_img(o, data):
                            st["logotype"]["ok"] += 1
                        else:
                            st["logotype"]["wrong"] += 1; files[lt_rel] = data
                    else:
                        st["logotype"]["missing"] += 1; files[lt_rel] = data

            got = []
            shots = art["gallery"][:6]
            for i, su in enumerate(shots, 1):
                rel = "gallery/steam/%d-%d.webp" % (appid, i)
                raw, _ = fetch_first([su])
                if not raw:
                    continue
                data, _ = webp(raw, max_w=1280)
                if not data:
                    continue
                got.append(i)
                if rel in existing:
                    o = old_bytes(rel)
                    if o and same_img(o, data):
                        st["gallery"]["ok"] += 1
                    else:
                        st["gallery"]["wrong"] += 1; files[rel] = data
                else:
                    st["gallery"]["missing"] += 1; files[rel] = data
            for i in range(len(shots) + 1, 7):
                if ("gallery/steam/%d-%d.webp" % (appid, i)) in existing:
                    st["gallery"]["wrong"] += 1
            return appid, files, st, got

        results = []
        with ThreadPoolExecutor(max_workers=6) as ex:
            for idx, res in enumerate(ex.map(process_appid, appids)):
                results.append(res)
                appid, files, st, got = res
                print("ART %d/%d appid=%d new=%d shots=%d" % (idx + 1, len(appids), appid, len(files), len(got)), flush=True)

        files = {}
        stats = {k: {"ok": 0, "wrong": 0, "missing": 0} for k in ("cover", "capsule", "header", "hero", "logo", "logotype", "gallery")}
        shots_by = {}
        for appid, f, st, got in results:
            files.update(f); shots_by[appid] = got
            for k, v in st.items():
                stats[k]["ok"] += v["ok"]; stats[k]["wrong"] += v["wrong"]; stats[k]["missing"] += v["missing"]
        out["art"] = stats
        out["files_to_upload"] = len(files)

        mismatch = []
        for r in games:
            det = meta.get(int(r.steam_appid), ({}, {}))[1]
            sname = str(det.get("name") or "")
            if not sname:
                continue
            ln = re.sub(r"[^0-9a-z\u0600-\u06FF]+", " ", str(r.title or "").lower()).strip()
            sn = re.sub(r"[^0-9a-z\u0600-\u06FF]+", " ", sname.lower()).strip()
            if ln and sn and ln not in sn and sn not in ln:
                mismatch.append({"id": int(r.id), "title": r.title, "steam": sname})
        out["name_mismatch"] = mismatch[:30]

        if APPLY and files and tok:
            ref = gh("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch), tok=tok)
            base_sha = ref["object"]["sha"]
            base_tree = gh("GET", "/repos/%s/git/commits/%s" % (repo, base_sha), tok=tok)["tree"]["sha"]
            items = sorted(files.items())

            def mkblob(item):
                rel, data = item
                return {"path": rel, "mode": "100644", "type": "blob",
                        "sha": gh("POST", "/repos/%s/git/blobs" % repo,
                                  {"content": base64.b64encode(data).decode(), "encoding": "base64"}, tok=tok)["sha"]}

            tree = []
            with ThreadPoolExecutor(max_workers=8) as ex:
                for i, node in enumerate(ex.map(mkblob, items)):
                    tree.append(node)
                    if i % 25 == 0:
                        print("BLOB %d/%d" % (i + 1, len(items)), flush=True)
            new_tree = gh("POST", "/repos/%s/git/trees" % repo, {"base_tree": base_tree, "tree": tree}, tok=tok)["sha"]
            commit = gh("POST", "/repos/%s/git/commits" % repo,
                        {"message": "steamart: current Steam art types per appid", "tree": new_tree, "parents": [base_sha]}, tok=tok)["sha"]
            gh("PATCH", "/repos/%s/git/refs/heads/%s" % (repo, branch), {"sha": commit, "force": False}, tok=tok)
            out["committed"] = commit
            print("COMMITTED %s" % commit, flush=True)
        elif APPLY:
            out["commit_skipped"] = "no token" if not tok else "no changes"

        changed = 0
        for r in games:
            appid = int(r.steam_appid)
            cover = "%s/covers/steam/%d.webp" % (JS, appid)
            shots = ["%s/gallery/steam/%d-%d.webp" % (JS, appid, i) for i in shots_by.get(appid, [])]
            new_imgs = [cover] + shots
            gm = []
            for item in (r.gallery_media or []):
                u = str((item or {}).get("url") or "") if isinstance(item, dict) else ""
                ul = u.lower()
                if any(h in ul for h in ("steamstatic", "steamcdn", "steampowered")):
                    continue
                if any(x in ul for x in ("/covers/steam/", "/heroes/steam/", "/logos/steam/", "/capsules/steam/", "/headers/steam/", "/logotypes/steam/")):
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
        print("DB_CHANGED %d" % changed, flush=True)

        def ok(u):
            rel = u.replace(JS + "/", "").replace(RAW + "/", "")
            for base in (JS, RAW):
                raw, ct, st = http("%s/%s" % (base, rel), timeout=7, limit=64)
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
        print("VERIFY %d/%d" % (len(checks) - len(bad), len(checks)), flush=True)
        vt = {}
        for kind, rel in (("capsule", "capsules/steam/%d.webp"), ("header", "headers/steam/%d.webp"), ("hero", "heroes/steam/%d.webp"), ("logo", "logos/steam/%d.webp")):
            with ThreadPoolExecutor(max_workers=16) as ex:
                vs = list(ex.map(lambda a: ok("%s/%s" % (JS, rel % a)), appids))
            vt[kind] = "%d/%d" % (sum(1 for v in vs if v), len(appids))
        out["verify_types"] = vt
        print("VERIFY_TYPES " + json.dumps(vt), flush=True)
    except Exception as exc:
        out["error"] = "%s: %s" % (type(exc).__name__, str(exc)[:300])
        print("ERROR " + out["error"], flush=True)
    finally:
        db.close()
    print("STEAMART " + json.dumps(out, ensure_ascii=False, default=str)[:12000], flush=True)


main()
