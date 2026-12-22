"""Fast DB-only dump of game listings and their download parts/editions (no network)."""
import sys, os, json, base64, zlib, datetime
from collections import defaultdict

sys.path.insert(0, "/app")


def b64out(obj):
    s = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(s, 9)).decode("ascii"))


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func

    out = {"at": datetime.datetime.utcnow().isoformat() + "Z"}
    db = SessionLocal()
    try:
        out["counts"] = {}
        for st, kind, n in db.query(M.DownloadListing.status, M.DownloadListing.kind,
                                    func.count(M.DownloadListing.id)).group_by(
                M.DownloadListing.status, M.DownloadListing.kind).all():
            out["counts"].setdefault(str(st), {})[str(kind)] = int(n)

        src_by = defaultdict(list)
        try:
            for ls, ss in db.query(M.ListingSource, M.SourceSite).join(
                    M.SourceSite, M.ListingSource.source_id == M.SourceSite.id).order_by(
                    M.ListingSource.listing_id, M.ListingSource.sort_order).all():
                src_by[ls.listing_id].append({"name": getattr(ss, "name", ""),
                                              "url": getattr(ss, "url", ""),
                                              "kind": getattr(ss, "kind", "")})
        except Exception as e:
            out["listing_sources_err"] = repr(e)[:200]

        eds_by = defaultdict(list)
        for e in db.query(M.ListingEdition).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all():
            eds_by[e.listing_id].append({
                "id": e.id, "kind": e.kind, "platform": e.platform,
                "title": e.title or "", "version": e.version or "",
                "size_label": e.size_label or "", "file_format": e.file_format or "",
                "is_default": bool(e.is_default), "sort_order": e.sort_order,
                "archive_password": e.archive_password or "",
                "parts": e.download_parts or [],
            })

        cols = [c.name for c in M.DownloadListing.__table__.columns]
        has_price = "price_toman" in cols
        rows = []
        for r in db.query(M.DownloadListing).order_by(M.DownloadListing.id).all():
            if r.kind != "game":
                continue
            rows.append({
                "id": r.id, "slug": r.slug, "title": r.title, "status": r.status,
                "source_site_name": r.source_site_name or "",
                "source_site_url": r.source_site_url or "",
                "sources": src_by.get(r.id, []),
                "steam_appid": r.steam_appid,
                "game_listing_id": r.game_listing_id,
                "version": r.version or "", "latest_version": r.latest_version or "",
                "file_size_label": r.file_size_label or "", "file_format": r.file_format or "",
                "price_toman": getattr(r, "price_toman", None) if has_price else None,
                "archive_password": r.archive_password or "",
                "created_at": str(r.created_at), "published_at": str(r.published_at),
                "view_count": r.view_count, "download_count": r.download_count,
                "download_parts": r.download_parts or [],
                "editions": eds_by.get(r.id, []),
                "moderation_note": (r.moderation_note or "")[:300],
                "description_len": len(r.description or ""), "body_len": len(r.body or ""),
            })
        out["game_listings"] = rows
        out["game_status_counts"] = {}
        for d in rows:
            out["game_status_counts"][d["status"]] = out["game_status_counts"].get(d["status"], 0) + 1

        other = []
        for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").all():
            if r.kind == "game":
                continue
            eds = eds_by.get(r.id, [])
            n = len(r.download_parts or []) + sum(len(e["parts"]) for e in eds)
            if n == 0:
                other.append({"id": r.id, "title": r.title, "kind": r.kind,
                              "source_site_url": r.source_site_url or ""})
        out["approved_other_no_parts"] = other
    finally:
        db.close()

    print(json.dumps(out, ensure_ascii=False, default=str))
    b64out(out)


if __name__ == "__main__":
    main()
