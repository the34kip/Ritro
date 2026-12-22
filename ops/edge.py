"""Inspect a few listings and list game candidates (read-only)."""
import sys, os, json, base64
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M


def arg():
    raw = os.environ.get("OPS_ARG_B64") or ""
    if not raw:
        return {}
    try:
        return json.loads(base64.b64decode(raw).decode())
    except Exception:
        return {}


def main():
    a = arg()
    ids = a.get("ids") or [128, 129, 120, 122, 126, 127, 130]
    db = SessionLocal()
    DL = M.DownloadListing
    out = {}
    try:
        from sqlalchemy import text
        try:
            out["_alembic"] = db.execute(text("select version_num from alembic_version")).scalar()
        except Exception as e:
            out["_alembic"] = "err " + str(e)[:80]
        cols = [c.name for c in DL.__table__.columns]
        out["_has_price_col"] = "price_toman" in cols
        for lid in ids:
            r = db.get(DL, lid)
            if not r:
                out[str(lid)] = None
                continue
            out[str(lid)] = {
                "id": r.id, "title": r.title, "slug": r.slug, "kind": r.kind, "status": r.status,
                "source": r.source_site_name, "source_url": r.source_site_url,
                "price_toman": getattr(r, "price_toman", "NO_COL"),
                "version": r.version, "latest_version": r.latest_version,
                "file_size_label": r.file_size_label, "file_format": r.file_format,
                "game_listing_id": r.game_listing_id, "tags": list(r.tags or []),
                "summary": r.summary, "description": (r.description or "")[:3000],
                "body": (r.body or "")[:800],
                "download_parts": r.download_parts, "images": r.images,
                "gallery_media": r.gallery_media, "pinned_related": r.pinned_related,
            }
        q = db.query(DL).filter(DL.kind.in_(("game", "featured"))).order_by(DL.id).all()
        out["_games"] = [
            {"id": g.id, "title": g.title, "slug": g.slug, "status": g.status,
             "steam_appid": getattr(g, "steam_appid", None), "tags": list(g.tags or [])[:10]}
            for g in q
        ]
    finally:
        db.close()
    print(json.dumps(out, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
