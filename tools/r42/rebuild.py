import sys, json, gzip, base64, urllib.request
from collections import Counter
from datetime import datetime

sys.path.insert(0, "/app")
from sqlalchemy import text
from app.db.session import SessionLocal
from app import models as M

JS = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main"
FLAG_NOTE = "R42: لینک دانلود در دسترس نیست — بررسی شود"
UA = {"User-Agent": "Mozilla/5.0 (compatible; RitroHub/1.0)"}


def url_ok(url, timeout=6):
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 400
    except Exception:
        return None


db = SessionLocal()
try:
    tbl = M.DownloadListing.__table__
    cols = {c.name for c in tbl.columns}
    snap = json.loads(gzip.decompress(base64.b64decode(db.get(M.AppSetting, "r42_snapshot_v1").value)).decode("utf-8"))
    health = json.loads(db.get(M.AppSetting, "r42_health_v1").value)
    rows = snap["listings"]
    eds = snap.get("editions") or {}
    srcs = snap.get("sources") or {}
    clis = snap.get("clients") or {}

    js_probe = url_ok(JS + "/covers/steam/105600.webp")
    js_ok = bool(js_probe)

    keep = []
    for r in rows:
        if r["status"] != "approved":
            continue
        lid = str(r["id"])
        h = health.get(lid) or {}
        healthy = bool(h.get("ok"))
        new = {k: v for k, v in r.items() if k in cols}
        appid = new.get("steam_appid")
        if new["id"] == 10:
            appid = 524220
            new["steam_appid"] = 524220
        old_imgs = new.get("images") or []
        if appid:
            cover = "%s/covers/steam/%s.webp" % (JS, appid)
            have = url_ok(cover) if js_ok else True
            imgs = [cover] if have is not False else ([old_imgs[0]] if old_imgs else [])
            for i in range(1, 7):
                g = "%s/gallery/steam/%s-%d.webp" % (JS, appid, i)
                ok = url_ok(g) if js_ok else True
                if ok is not False:
                    imgs.append(g)
            new["images"] = imgs
            new["gallery_media"] = []
        else:
            new["images"] = old_imgs
        new["status"] = "approved" if healthy else "unpublished"
        new["moderation_note"] = "" if healthy else FLAG_NOTE
        keep.append((new, healthy, appid))

    kept_approved = {str(n["id"]) for n, _, _ in keep if n["status"] == "approved"}
    for n, _, _ in keep:
        gid = n.get("game_listing_id")
        if gid and str(gid) not in kept_approved:
            n["game_listing_id"] = None
        for k, v in list(n.items()):
            if isinstance(v, str) and k.endswith("_at"):
                try:
                    n[k] = datetime.fromisoformat(v.replace("Z", "+00:00"))
                except Exception:
                    n[k] = None

    db.execute(text("DELETE FROM comment_stars"))
    db.execute(text("DELETE FROM download_comments"))
    for t in ("listing_ratings", "download_favourites", "download_views", "collection_listings",
              "listing_patches", "listing_editions", "listing_sources", "listing_clients",
              "listing_reports", "telegram_outbox"):
        db.execute(text("DELETE FROM %s" % t))
    db.execute(text("DELETE FROM download_listings"))

    db.execute(tbl.insert(), [n for n, _, _ in keep])
    ed_rows = []
    for n, _, _ in keep:
        for e in eds.get(str(n["id"]), []):
            ed = dict(e)
            ed["listing_id"] = n["id"]
            ed_rows.append(ed)
    if ed_rows:
        db.execute(M.ListingEdition.__table__.insert(), ed_rows)
    s_rows = []
    c_rows = []
    for n, _, _ in keep:
        for s in srcs.get(str(n["id"]), []):
            s_rows.append({"listing_id": n["id"], "source_id": s["source_id"], "sort_order": s.get("sort_order", 0)})
        for c in clis.get(str(n["id"]), []):
            c_rows.append({"listing_id": n["id"], "source_id": c["source_id"], "sort_order": c.get("sort_order", 0)})
    if s_rows:
        db.execute(M.ListingSource.__table__.insert(), s_rows)
    if c_rows:
        db.execute(M.ListingClient.__table__.insert(), c_rows)
    db.execute(text("SELECT setval('download_listings_id_seq', (SELECT COALESCE(MAX(id),1) FROM download_listings))"))
    db.execute(text("SELECT setval('listing_editions_id_seq', (SELECT COALESCE(MAX(id),1) FROM listing_editions))"))

    cnt = Counter()
    for n, _, _ in keep:
        if n["status"] == "approved":
            for t in (n.get("tags") or []):
                cnt[t] += 1
    for tag in db.query(M.Tag).all():
        tag.usage_count = cnt.get(tag.name, 0)
    db.commit()
    # tag cleanup: delete zero-use tags and merge bilingual duplicates (Indie / ایندی)
    try:
        from app.services.tags import purge_unused_tags
        removed_tags = purge_unused_tags(db, grace_hours=0.0)
        db.commit()
    except Exception:
        removed_tags = 0

    by = Counter("%s/%s" % (n["kind"], n["status"]) for n, _, _ in keep)
    report = {
        "removed_total": len(rows),
        "removed_by": dict(Counter("%s/%s" % (r["kind"], r["status"]) for r in rows)),
        "readded_total": len(keep),
        "by": dict(by),
        "with_appid": sum(1 for n, _, _ in keep if n.get("steam_appid")),
        "flagged_unpublished": [n["id"] for n, _, _ in keep if n["status"] == "unpublished"],
        "approved": [n["id"] for n, _, _ in keep if n["status"] == "approved"],
        "jsdelivr_reachable": js_ok,
        "removed_tags": removed_tags,
    }
    row = db.get(M.AppSetting, "r42_report_v1")
    if row is None:
        db.add(M.AppSetting(key="r42_report_v1", value=json.dumps(report, ensure_ascii=False)))
    else:
        row.value = json.dumps(report, ensure_ascii=False)
    db.commit()
    print("R42_REPORT", json.dumps(report, ensure_ascii=False))
finally:
    db.close()
