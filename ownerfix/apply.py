import os, sys, json, base64, re
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

IDS = [24, 25, 26, 27, 109, 110, 112, 113, 115]
DEFAULT_PW = "www.par30game.ir"
BAD_SIZE = re.compile(r"^\s*[\d.]+\s*(MB|GB|مگابایت|گیگابایت)\s*$", re.I)


def arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


MODE = arg() or "dry"
apply_on = MODE in ("apply", "apply+images")


def emit(tag, obj):
    print("OFD " + tag + " " + json.dumps(obj, ensure_ascii=False, default=str), flush=True)


def fname(p):
    url = str((p or {}).get("url") or "")
    return url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]


def family(p):
    n = fname(p).lower()
    if "crack.only" in n or "crackonly" in n or "crack_only" in n:
        return ("crack", "Crack Only - ARTIFACT", "Crack")
    if "deluxe" in n:
        return ("deluxe", "Deluxe Edition - ARTIFACT", "Deluxe Edition")
    if "fitgirl" in n:
        return ("fitgirl", "FitGirl", "FitGirl")
    if "elamigos" in n:
        return ("elamigos", "ElAmigos", "ElAmigos")
    if "rune" in n:
        return ("rune", "RUNE", "RUNE")
    base = re.sub(r"(?:[._-]part\d+|\.[a-z0-9]{2,4})$", "", n)[:40]
    return ("x:" + base, base or "PC", base)


def relabel(parts, title):
    out = []
    total = len(parts)
    for i, p in enumerate(parts, 1):
        q = dict(p) if isinstance(p, dict) else {"url": str(p)}
        q["label"] = (title if total == 1 else "%s (%d)" % (title, i))[:60]
        out.append(q)
    return out


db = SessionLocal()
try:
    for lid in IDS:
        r = db.get(M.DownloadListing, lid)
        if not r:
            emit("RESULT", {"id": lid, "missing": True})
            continue
        res = {"id": lid, "title": r.title, "changes": [], "errors": []}
        eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all()
        for e in list(eds):
            title = (e.title or "").strip()
            ver = (e.version or "").strip()
            parts = list(e.download_parts or [])
            if not parts:
                continue
            bad = bool(BAD_SIZE.match(title)) or bool(BAD_SIZE.match((e.size_label or "").strip()))
            if not bad and ver:
                continue
            fam_idx = {}
            order = []
            for p in parts:
                key, t, v = family(p)
                if key not in fam_idx:
                    fam_idx[key] = {"title": t, "version": v, "parts": []}
                    order.append(key)
                fam_idx[key]["parts"].append(p)
            order.sort(key=lambda k: 1 if k == "crack" else 0)
            first = order[0]
            main = fam_idx[first]
            nt = main["title"] if (bad or not title) else title
            change = {"edition": e.id, "from": title, "ver": ver, "to": nt, "groups": [(fam_idx[k]["title"], len(fam_idx[k]["parts"])) for k in order]}
            res["changes"].append(change)
            if apply_on:
                e.title = nt[:120]
                e.version = (ver if (ver and not BAD_SIZE.match(ver)) else main["version"])[:40]
                if BAD_SIZE.match((e.size_label or "").strip()):
                    e.size_label = ""
                e.download_parts = relabel(main["parts"], nt)
                so = int(e.sort_order or 0)
                for k in order[1:]:
                    g = fam_idx[k]
                    so += 1
                    ne = M.ListingEdition(
                        listing_id=lid, kind="edition", platform="pc", title=g["title"][:120],
                        version=g["version"][:40], size_label="", file_format=(e.file_format or "RAR"),
                        notes="", download_parts=relabel(g["parts"], g["title"]),
                        archive_password=(e.archive_password or DEFAULT_PW)[:40], is_default=False, sort_order=so,
                    )
                    db.add(ne)
        db.flush()
        rver = (r.version or "").strip()
        if not rver or BAD_SIZE.match(rver):
            alle = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).all()
            defs = [x for x in alle if x.is_default] or list(alle)
            nv = (defs[0].version or defs[0].title or "PC").strip() if defs else "PC"
            res["changes"].append({"version": rver, "to": nv[:40]})
            if apply_on:
                r.version = nv[:40]
                r.latest_version = nv[:40]
        if apply_on and not (r.archive_password or "").strip():
            r.archive_password = DEFAULT_PW
            res["changes"].append({"password": DEFAULT_PW})
        if apply_on:
            db.commit()
        emit("RESULT", res)
    print("APPLY_DONE", MODE, flush=True)
finally:
    db.close()
