import sys, json, os, gzip, base64
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import func, text

db = SessionLocal()
out = {}
try:
    DL = M.DownloadListing
    out["counts"] = {}
    for st, kind, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
        out["counts"].setdefault(str(st), {})[str(kind)] = int(n)
    out["max_id"] = int(db.query(func.max(DL.id)).scalar() or 0)

    names = [c.name for c in DL.__table__.columns]
    def row(r, limit=220):
        d = {}
        for c in names:
            v = getattr(r, c)
            if isinstance(v, str):
                d[c] = v if len(v) <= limit else v[:limit] + "..."
            elif isinstance(v, list):
                d[c] = v
            else:
                d[c] = v.isoformat() if hasattr(v, "isoformat") else v
        return d

    lst = []
    for rid in range(1, 46):
        r = db.get(DL, rid)
        if not r:
            continue
        d = row(r)
        ed = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == rid).order_by(M.ListingEdition.id).all()
        d["editions"] = [{"id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title, "version": e.version,
                          "size": e.size_label, "format": e.file_format, "notes": (e.notes or "")[:200],
                          "parts": e.download_parts, "pw": e.archive_password, "default": e.is_default} for e in ed]
        d["listing_sources"] = [x.source_id for x in db.query(M.ListingSource).filter(M.ListingSource.listing_id == rid).order_by(M.ListingSource.sort_order).all()]
        lst.append(d)
    out["listings"] = lst

    out["sources"] = [{"id": s.id, "name": s.name, "url": getattr(s, "url", None), "kind": getattr(s, "kind", ""), "active": bool(getattr(s, "is_active", True))}
                      for s in db.query(M.SourceSite).order_by(M.SourceSite.id).all()]

    out["users"] = []
    U = M.User
    ucols = [c.name for c in U.__table__.columns]
    for u in db.query(U).order_by(U.id).all():
        d = {k: getattr(u, k) for k in ("id", "username", "display_name", "role", "public_id", "steam_id", "is_pro") if k in ucols}
        d = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in d.items()}
        out["users"].append(d)

    try:
        A = M.UserAchievement
        out["achievements_total"] = int(db.query(func.count(A.id)).scalar() or 0)
        out["achievements_by_user"] = [(int(uid), int(n)) for uid, n in db.query(A.user_id, func.count(A.id)).group_by(A.user_id).all()]
        out["ach_cols"] = [c.name for c in A.__table__.columns]
    except Exception as e:
        out["achievements_err"] = repr(e)

    try:
        S = M.SteamCrawlerSettings
        out["crawler_settings"] = [{c.name: (getattr(s, c.name).isoformat() if hasattr(getattr(s, c.name), "isoformat") else getattr(s, c.name)) for c in S.__table__.columns} for s in db.query(S).all()]
        R = M.SteamCrawlerRun
        out["crawler_runs"] = [{"id": r.id, "status": r.status, "started": r.started_at.isoformat() if r.started_at else None,
                                "finished": r.finished_at.isoformat() if r.finished_at else None,
                                "payload": str(r.payload)[:300]} for r in db.query(R).order_by(R.id.desc()).limit(5).all()]
    except Exception as e:
        out["crawler_err"] = repr(e)

    try:
        out["alembic"] = db.execute(text("select version_num from alembic_version")).scalars().all()
    except Exception as e:
        out["alembic_err"] = repr(e)

    out["tables"] = list(db.execute(text("select tablename from pg_tables where schemaname='public' order by 1")).scalars().all())
finally:
    try:
        db.close()
    except Exception:
        pass
raw = json.dumps(out, ensure_ascii=False, default=str).encode()
print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())
