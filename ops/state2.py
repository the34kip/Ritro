import sys, json, gzip, base64
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import func, text

db = SessionLocal()
out = {}
try:
    DL = M.DownloadListing
    rows = db.query(DL).filter(DL.id >= 46).order_by(DL.id).all()
    items = []
    for r in rows:
        imgs = r.images or []
        gal = r.gallery_media or []
        parts = r.download_parts or []
        items.append({"id": r.id, "status": r.status, "kind": r.kind, "title": r.title, "slug": r.slug,
                      "src": r.source_site_name, "url": r.source_site_url, "steam": r.steam_appid,
                      "imgs": len(imgs), "gal": len(gal), "parts": len(parts), "tags": r.tags,
                      "ver": r.version, "size": r.file_size_label, "pw": r.archive_password,
                      "desc": (r.description or "")[:120], "summary": (r.summary or "")[:100],
                      "lsrc": [x.source_id for x in db.query(M.ListingSource).filter(M.ListingSource.listing_id == r.id).all()]})
    out["listings_46_plus"] = items
    full = []
    for rid in range(24, 36):
        r = db.get(DL, rid)
        if not r:
            continue
        full.append({"id": rid, "title": r.title, "description": r.description, "summary": r.summary,
                     "requirement": getattr(r, "requirements", None) or getattr(r, "system_requirements", None)})
    out["full_24_35"] = full

    A = M.UserAchievement
    out["ach_distinct_junk"] = {}
    for name, cnt in db.query(A.api_name, func.count(A.id)).group_by(A.api_name).order_by(func.count(A.id).desc()).limit(40).all():
        pass
    junk = ["checkedAt", "fetchedAt", "Count", "gameId", "version", "Achieved", "CurProgress", "MaxProgress", "UnlockTime", "miss", "CPU", "platinum", "trophies"]
    out["junk_rows"] = int(db.query(func.count(A.id)).filter(A.api_name.in_(junk)).scalar() or 0)
    out["junk_unlocked"] = int(db.query(func.count(A.id)).filter(A.api_name.in_(junk), A.unlocked == True).scalar() or 0)  # noqa
    out["real_rows"] = int(db.query(func.count(A.id)).filter(~A.api_name.in_(junk)).scalar() or 0)
    out["real_unlocked"] = int(db.query(func.count(A.id)).filter(~A.api_name.in_(junk), A.unlocked == True).scalar() or 0)  # noqa
    out["appids"] = [(int(a), int(n)) for a, n in db.query(A.appid, func.count(A.id)).group_by(A.appid).order_by(func.count(A.id).desc()).all()]
    out["tables"] = [t for t in db.execute(text("select tablename from pg_tables where schemaname='public' order by 1")).scalars().all()]
    try:
        out["steam_profiles_cols"] = [c.name for c in M.SteamProfile.__table__.columns]
        out["steam_profiles_sample"] = [{c.name: (str(getattr(p, c.name))[:60]) for c in M.SteamProfile.__table__.columns} for p in db.query(M.SteamProfile).limit(2).all()]
    except Exception as e:
        out["sp_err"] = repr(e)
    try:
        out["achievement_model_cols"] = [c.name for c in A.__table__.columns]
    except Exception as e:
        out["am_err"] = repr(e)
finally:
    try: db.close()
    except Exception: pass
raw = json.dumps(out, ensure_ascii=False, default=str).encode()
print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())
