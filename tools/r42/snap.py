import sys, json, gzip, base64
from collections import Counter
from urllib.parse import urlsplit

sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

db = SessionLocal()
try:
    DL = M.DownloadListing
    cols = [c.name for c in DL.__table__.columns]

    def rowdict(r):
        d = {}
        for c in cols:
            v = getattr(r, c)
            if hasattr(v, "isoformat"):
                v = v.isoformat()
            d[c] = v
        return d

    listings = [rowdict(r) for r in db.query(DL).order_by(DL.id).all()]
    eds = {}
    for e in db.query(M.ListingEdition).order_by(M.ListingEdition.id).all():
        eds.setdefault(str(e.listing_id), []).append({
            "kind": e.kind, "platform": e.platform, "title": e.title, "version": e.version,
            "size_label": e.size_label, "file_format": e.file_format, "notes": e.notes,
            "download_parts": e.download_parts, "archive_password": e.archive_password,
            "is_default": e.is_default, "sort_order": e.sort_order})
    srcs = {}
    for s in db.query(M.ListingSource).order_by(M.ListingSource.sort_order).all():
        srcs.setdefault(str(s.listing_id), []).append({"source_id": s.source_id, "sort_order": s.sort_order})
    clis = {}
    for c in db.query(M.ListingClient).order_by(M.ListingClient.sort_order).all():
        clis.setdefault(str(c.listing_id), []).append({"source_id": c.source_id, "sort_order": c.sort_order})
    src_rows = [{"id": s.id, "kind": s.kind, "name": s.name, "url": s.url, "logo": s.logo,
                 "platform": s.platform, "is_active": s.is_active}
                for s in db.query(M.SourceSite).order_by(M.SourceSite.id).all()]
    snap = {"version": 1, "listings": listings, "editions": eds, "sources": srcs,
            "clients": clis, "source_sites": src_rows}
    raw = json.dumps(snap, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    gz = gzip.compress(raw, 9)
    b64 = base64.b64encode(gz).decode()
    row = db.get(M.AppSetting, "r42_snapshot_v1")
    if row is None:
        db.add(M.AppSetting(key="r42_snapshot_v1", value=b64))
    else:
        row.value = b64
    db.commit()
    print("SNAPSHOT raw=%d gz=%d b64=%d" % (len(raw), len(gz), len(b64)))

    approved = [r for r in listings if r["status"] == "approved"]

    def all_parts(r):
        out = list(r.get("download_parts") or [])
        for e in eds.get(str(r["id"]), []):
            out += list(e.get("download_parts") or [])
        return out

    hosts = Counter()
    for r in listings:
        for p in all_parts(r):
            u = (p or {}).get("url") or ""
            hosts[urlsplit(u).netloc.lower()] += 1
    print("APPROVED", len(approved))
    print("APP_GAME_NO_APPID", [(r["id"], r["title"]) for r in approved if r["kind"] == "game" and not r.get("steam_appid")])
    print("APP_NO_PARTS", [(r["id"], r["kind"], r["title"]) for r in approved if not all_parts(r)])
    print("HOSTS", hosts.most_common(25))
    for r in approved:
        print("ROW", r["id"], r["kind"], r.get("steam_appid"), r.get("game_listing_id"),
              len(r.get("download_parts") or []), len(eds.get(str(r["id"]), [])),
              len(all_parts(r)), (r["title"] or "")[:44], "|", (r.get("source_site_url") or "")[:70])
finally:
    db.close()
