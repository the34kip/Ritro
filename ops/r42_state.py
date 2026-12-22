import sys, json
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

    def cover(r):
        imgs = r.images or []
        return imgs[0] if imgs else ""

    rows = []
    for r in db.query(DL).order_by(DL.id).all():
        if r.status not in ("approved", "pending", "unpublished"):
            continue
        rows.append({
            "id": r.id, "k": r.kind, "st": r.status, "t": r.title, "slug": r.slug,
            "appid": r.steam_appid, "game": r.game_listing_id,
            "cov": cover(r)[:140], "nimg": len(r.images or []),
            "parts": len(r.download_parts or []),
            "src": (r.source_site_name or "")[:30], "srcu": (r.source_site_url or "")[:120],
            "tags": (r.tags or [])[:8], "ed": 0,
        })
    out["listings"] = rows

    out["tables"] = {}
    for name in ("collections", "collection_listings", "listing_patches", "listing_editions", "listing_sources",
                 "download_comments", "comment_stars", "download_favourites", "download_views", "tags",
                 "listing_ratings", "source_sites", "users", "app_settings", "steam_profiles",
                 "telegram_outbox", "content_submissions", "bot_localizations"):
        try:
            out["tables"][name] = int(db.execute(text('select count(*) from "%s"' % name)).scalar() or 0)
        except Exception as e:
            out["tables"][name] = "ERR " + str(e)[:60]
    try:
        out["collections"] = [dict(r._mapping) for r in db.execute(text("select * from collections order by id")).all()]
    except Exception as e:
        out["collections"] = "ERR " + str(e)[:80]
    try:
        out["settings"] = {r.key: (str(r.value)[:120]) for r in db.query(M.AppSetting).all()}
    except Exception as e:
        out["settings"] = "ERR " + str(e)[:80]
    try:
        out["sources"] = [{"id": s.id, "name": s.name, "url": getattr(s, "url", getattr(s, "base_url", "")), "active": bool(getattr(s, "is_active", True))}
                          for s in db.query(M.SourceSite).order_by(M.SourceSite.id).all()]
    except Exception as e:
        out["sources"] = "ERR " + str(e)[:80]
    try:
        out["users"] = [(u.id, u.username, u.role) for u in db.query(M.User).order_by(M.User.id).all()]
    except Exception as e:
        out["users"] = "ERR " + str(e)[:80]
finally:
    try:
        db.close()
    except Exception:
        pass
print(json.dumps(out, ensure_ascii=False, default=str))
