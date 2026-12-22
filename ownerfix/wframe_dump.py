import os, sys, json, base64
sys.path.insert(0, "/app")


def main():
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    out = []
    try:
        ids = [108, 114, 118, 137, 138, 143, 144, 145, 146, 147, 162]
        for r in db.query(M.DownloadListing).filter(M.DownloadListing.id.in_(ids)).order_by(M.DownloadListing.id).all():
            eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == r.id).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all()
            out.append({
                "id": r.id, "title": r.title, "status": r.status, "kind": r.kind,
                "version": r.version, "file_size_label": r.file_size_label, "file_format": r.file_format,
                "source_site_url": r.source_site_url, "source_site_name": r.source_site_name,
                "steam_appid": getattr(r, "steam_appid", None),
                "archive_password": r.archive_password,
                "parts": r.download_parts or [],
                "editions": [{"id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title,
                              "version": e.version, "size_label": e.size_label, "file_format": e.file_format,
                              "is_default": e.is_default, "archive_password": e.archive_password,
                              "parts": e.download_parts or []} for e in eds],
            })
    finally:
        db.close()
    s = json.dumps(out, ensure_ascii=False, default=str)
    print("RESULT_LEN", len(s))
    for i in range(0, len(s), 50000):
        print("CHUNK", i // 50000, s[i:i + 50000])


main()
