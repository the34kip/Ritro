"""Compact DB dump of game listings for the download-link audit (no network, tiny output)."""
import sys, json, base64, zlib, datetime
from collections import defaultdict

sys.path.insert(0, "/app")


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func

    out = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    db = SessionLocal()
    try:
        counts = {}
        for st, kind, n in db.query(M.DownloadListing.status, M.DownloadListing.kind,
                                    func.count(M.DownloadListing.id)).group_by(
                M.DownloadListing.status, M.DownloadListing.kind).all():
            counts.setdefault(str(st), {})[str(kind)] = int(n)
        out["counts"] = counts

        src_by = defaultdict(list)
        try:
            for ls, ss in db.query(M.ListingSource, M.SourceSite).join(
                    M.SourceSite, M.ListingSource.source_id == M.SourceSite.id).order_by(
                    M.ListingSource.listing_id, M.ListingSource.sort_order).all():
                src_by[ls.listing_id].append([getattr(ss, "name", ""), getattr(ss, "url", "")[:120]])
        except Exception as e:
            out["src_err"] = repr(e)[:120]

        eds_by = defaultdict(list)
        for e in db.query(M.ListingEdition).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all():
            eds_by[e.listing_id].append({
                "id": e.id, "k": e.kind, "p": e.platform, "t": (e.title or "")[:60],
                "v": (e.version or "")[:30], "d": bool(e.is_default),
                "parts": [[str(p.get("label") or "")[:50], str(p.get("url") or ""),
                           bool(p.get("hosted"))] for p in (e.download_parts or []) if isinstance(p, dict)],
            })

        def parts_of(raw):
            return [[str(p.get("label") or "")[:50], str(p.get("url") or ""),
                     bool(p.get("hosted"))] for p in (raw or []) if isinstance(p, dict)]

        games = []
        for r in db.query(M.DownloadListing).filter(M.DownloadListing.kind == "game").order_by(M.DownloadListing.id).all():
            e = eds_by.get(r.id, [])
            lp = parts_of(r.download_parts)
            games.append({
                "id": r.id, "t": (r.title or "")[:70], "st": r.status,
                "src": (r.source_site_name or "")[:30], "surl": (r.source_site_url or "")[:200],
                "sources": src_by.get(r.id, []),
                "appid": r.steam_appid, "glid": r.game_listing_id,
                "v": (r.version or "")[:30],
                "parts": lp,
                "eds": e,
            })
        out["games"] = games
        out["other_no_parts"] = []
        for r in db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").all():
            if r.kind == "game":
                continue
            n = len(r.download_parts or []) + sum(len(x["parts"]) for x in eds_by.get(r.id, []))
            if n == 0:
                out["other_no_parts"].append([r.id, (r.title or "")[:50], r.kind, (r.source_site_url or "")[:120]])
    finally:
        db.close()

    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"))


if __name__ == "__main__":
    main()
