"""Pally ops: read-only live state dump (no writes).
Prints one JSON line: counts, listings 20-39 with editions/sources, registry sources,
approved listing summaries, crawler state, upload folder count.
"""
import sys, json, os
sys.path.insert(0, "/app")


def iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func

    db = SessionLocal()
    out = {}
    try:
        DL = M.DownloadListing
        out["counts"] = {}
        for st, kind, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
            out["counts"].setdefault(str(st), {})[str(kind)] = int(n)
        out["max_id"] = int(db.query(func.max(DL.id)).scalar() or 0)

        def row_full(r, limit=3000):
            d = {}
            for c in DL.__table__.columns:
                v = getattr(r, c.name)
                if isinstance(v, str):
                    d[c.name] = v if len(v) <= limit else v[:limit] + "…"
                elif isinstance(v, list):
                    d[c.name] = v
                else:
                    d[c.name] = iso(v)
            return d

        rows = []
        for rid in list(range(20, 40)) + [36]:
            if any(x["id"] == rid for x in rows):
                continue
            r = db.get(DL, rid)
            if r is None:
                continue
            d = row_full(r)
            ed = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == rid).order_by(M.ListingEdition.id).all()
            d["editions"] = [{
                "id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title,
                "version": e.version, "size_label": e.size_label, "file_format": e.file_format,
                "notes": (e.notes or "")[:300], "parts": e.download_parts,
                "password": e.archive_password, "is_default": e.is_default, "sort_order": e.sort_order,
            } for e in ed]
            d["listing_sources"] = [{"source_id": x.source_id, "sort_order": x.sort_order}
                                    for x in db.query(M.ListingSource).filter(M.ListingSource.listing_id == rid).order_by(M.ListingSource.sort_order).all()]
            d["listing_clients"] = [x.source_id for x in db.query(M.ListingClient).filter(M.ListingClient.listing_id == rid).all()]
            rows.append(d)
        out["listings"] = rows

        out["sources"] = [{"id": s.id, "name": s.name, "url": s.url, "kind": getattr(s, "kind", ""), "is_active": bool(getattr(s, "is_active", True))}
                          for s in db.query(M.SourceSite).order_by(M.SourceSite.id).all()]

        appr = db.query(DL).filter(DL.status == "approved").order_by(DL.id).all()
        out["approved"] = []
        for r in appr:
            ed = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == r.id).order_by(M.ListingEdition.id).all()
            out["approved"].append({
                "id": r.id, "title": r.title, "kind": r.kind, "slug": r.slug,
                "images": r.images or [],
                "gallery_media": r.gallery_media or [],
                "download_parts": r.download_parts or [],
                "editions": [{"id": e.id, "title": e.title, "platform": e.platform, "kind": e.kind,
                              "parts": e.download_parts, "is_default": e.is_default} for e in ed],
                "source_site_name": r.source_site_name, "source_site_url": r.source_site_url,
                "source_id": r.source_id,
                "listing_sources": [x.source_id for x in db.query(M.ListingSource).filter(M.ListingSource.listing_id == r.id).all()],
                "archive_password": r.archive_password, "file_size_label": r.file_size_label,
                "file_format": r.file_format, "version": r.version, "tags": r.tags or [],
                "steam_appid": r.steam_appid, "published_at": iso(r.published_at),
                "updated_at": iso(r.updated_at),
            })

        try:
            S = M.SteamCrawlerSettings
            row = db.query(S).first()
            out["crawler_settings"] = None if row is None else {c.name: iso(getattr(row, c.name)) for c in S.__table__.columns}
            R = M.SteamCrawlerRun
            runs = db.query(R).order_by(R.id.desc()).limit(3).all()
            out["crawler_runs"] = [{"id": x.id, "status": x.status, "started_at": iso(x.started_at), "finished_at": iso(x.finished_at), "payload": x.payload} for x in runs]
        except Exception as e:
            out["crawler_err"] = repr(e)

        try:
            CP = M.Company
            out["company_count"] = int(db.query(func.count(CP.id)).scalar() or 0)
        except Exception:
            pass

        try:
            out["uploads_listings_count"] = len(os.listdir("/data/uploads/listings"))
        except Exception as e:
            out["uploads_err"] = repr(e)
    finally:
        try:
            db.close()
        except Exception:
            pass
    print(json.dumps(out, ensure_ascii=False, default=str))


main()
