import sys, os, shutil, time
from datetime import datetime, timezone
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import func

db = SessionLocal()
now = datetime.now(timezone.utc)

def outl(k, v):
    print(f"{k}: {v}")

try:
    cands = ["/app/site/data/uploads", "/data/uploads", "/app/data/uploads", "/app/uploads"]
    up = next((c for c in cands if os.path.isdir(c)), None)
    if up is None:
        up = "/app/site/data/uploads"
        os.makedirs(os.path.join(up, "listings"), exist_ok=True)
    outl("uploads_dir", up)
    dst_rel = None
    src_asset = "/tmp/ops_assets/pally-cover.webp"
    if os.path.isfile(src_asset):
        ldir = os.path.join(up, "listings")
        os.makedirs(ldir, exist_ok=True)
        fn = "pally-cover-600.webp"
        shutil.copyfile(src_asset, os.path.join(ldir, fn))
        dst_rel = "/data/uploads/listings/" + fn
        outl("cover_written", dst_rel)
    else:
        outl("cover_written", "NO ASSET")

    DL = M.DownloadListing
    r36 = db.get(DL, 36)
    if r36:
        s = db.query(M.SourceSite).filter((M.SourceSite.url == "https://pally.com/") | (M.SourceSite.name == "Pally")).first()
        if not s:
            s = M.SourceSite(name="Pally", url="https://pally.com/", kind="source", is_active=True)
            db.add(s)
            db.flush()
        outl("pally_source", (s.id, s.name, s.url))
        r36.source_id = s.id
        r36.source_site_name = "Pally"
        r36.source_site_url = "https://pally.com/"
        if dst_rel:
            r36.images = [dst_rel]
        for x in db.query(M.ListingSource).filter(M.ListingSource.listing_id == 36).all():
            db.delete(x)
        db.flush()
        db.add(M.ListingSource(listing_id=36, source_id=s.id, sort_order=0))
        db.flush()
    else:
        outl("pally_listing", "missing")

    published = []
    for r in db.query(DL).filter(DL.kind == "game", DL.status.in_(["pending", "unpublished"])).order_by(DL.id).all():
        imgs = r.images or []
        parts = r.download_parts or []
        eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == r.id).all()
        edparts = sum(len(e.download_parts or []) for e in eds)
        ok = (r.steam_appid is not None and bool(imgs) and "steamstatic" in (imgs[0] or "")
              and (r.parts or parts or edparts) and len(r.description or "") >= 80
              and r.title and "par30games.net" in (r.source_site_url or ""))
        if ok:
            r.status = "approved"
            if not r.published_at:
                r.published_at = now
            published.append(r.id)
    outl("published_games", published)

    A = M.UserAchievement
    JUNK = ["checkedAt", "fetchedAt", "Count", "gameId", "version", "Achieved", "CurProgress",
            "MaxProgress", "UnlockTime", "miss", "CPU", "platinum", "trophies"]
    del_n = db.query(A).filter(A.api_name.in_(JUNK)).delete(synchronize_session=False)
    outl("ach_deleted_junk", del_n)
    db.flush()

    appids = [int(a) for (a,) in db.query(A.appid).distinct().all()]
    titles = {}
    for r in db.query(DL).filter(DL.steam_appid.in_(appids)).all():
        if r.steam_appid and r.title:
            titles[int(r.steam_appid)] = r.title
    missing = [a for a in appids if a not in titles]

    import urllib.request, json as _json
    from concurrent.futures import ThreadPoolExecutor

    def fetch(a):
        try:
            url = f"https://store.steampowered.com/api/appdetails?appids={a}&l=en&cc=us"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = _json.loads(resp.read().decode("utf-8", "replace"))
            d = data.get(str(a)) or {}
            if d.get("success"):
                return a, (d.get("data") or {}).get("name") or ""
        except Exception:
            pass
        return a, ""

    got = 0
    if missing:
        with ThreadPoolExecutor(max_workers=8) as ex:
            for a, name in ex.map(fetch, missing):
                if name:
                    titles[a] = name
                    got += 1
    outl("titles_from_store", got)
    rows = db.query(A).all()
    upd = 0
    for row in rows:
        nm = titles.get(int(row.appid))
        if nm and (not row.game_title or row.game_title.startswith("App ")) and row.game_title != nm:
            row.game_title = nm
            upd += 1
    outl("ach_titles_updated", upd)

    from app.services import achievements as achsvc
    need = {}
    for row in rows:
        if not (row.icon_hash or "").strip():
            need.setdefault(int(row.appid), []).append(row)
    filled = 0
    t0 = time.time()

    def fsch(a):
        try:
            return a, achsvc.fetch_schema_icon_hashes(a, api_key="")
        except Exception:
            return a, {}

    addrs = list(need.keys())[:35]
    if addrs:
        with ThreadPoolExecutor(max_workers=6) as ex:
            for a, hashes in ex.map(fsch, addrs):
                if hashes:
                    for row in need.get(a, []):
                        h = hashes.get(row.api_name or "")
                        if h and not (row.icon_hash or "").strip():
                            row.icon_hash = h
                            filled += 1
    outl("ach_icons_filled", filled)
    db.commit()
    tot = int(db.query(func.count(A.id)).scalar() or 0)
    unc = int(db.query(func.count(A.id)).filter(A.unlocked.is_(True)).scalar() or 0)
    outl("ach_after", (tot, unc))
    outl("status_counts", dict(((str(s), int(n)) for s, n in db.query(DL.status, func.count(DL.id)).group_by(DL.status).all())))
finally:
    try:
        db.close()
    except Exception:
        pass
