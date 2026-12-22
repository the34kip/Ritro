import os, sys, json, shutil
from datetime import datetime, timezone
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import func

db = SessionLocal()
out = {}
def log(k, v):
    out[k] = v
    print(f"{k}: {v}", flush=True)

try:
    try:
        from app.services.webp_media import uploads_root
        up = str(uploads_root())
    except Exception:
        up = "/app/site/data/uploads"
    dst = None
    src = "/tmp/ops_assets/pally-cover.webp"
    if os.path.isfile(src):
        ldir = os.path.join(up, "listings")
        os.makedirs(ldir, exist_ok=True)
        shutil.copyfile(src, os.path.join(ldir, "pally-cover-600.webp"))
        dst = "/data/uploads/listings/pally-cover-600.webp"
    log("uploads_dir", up)
    log("cover_written", dst or "NO ASSET")
    DL = M.DownloadListing
    r36 = db.get(DL, 36)
    if r36:
        s = db.query(M.SourceSite).filter((M.SourceSite.url == "https://pally.com/") | (M.SourceSite.name == "Pally")).first()
        if not s:
            s = M.SourceSite(name="Pally", url="https://pally.com/", kind="source", is_active=True)
            db.add(s)
            db.flush()
        r36.source_id = s.id
        r36.source_site_name = "Pally"
        r36.source_site_url = "https://pally.com/"
        if dst:
            r36.images = [dst]
        db.query(M.ListingSource).filter(M.ListingSource.listing_id == 36).delete(synchronize_session=False)
        db.add(M.ListingSource(listing_id=36, source_id=s.id, sort_order=0))
        log("pally_source", [s.id, s.name, s.url, r36.images])
    now = datetime.now(timezone.utc)
    approved = []
    reviewed = []
    for r in db.query(DL).filter(DL.kind == "game", DL.status.in_(["pending", "unpublished"])).order_by(DL.id).all():
        imgs = r.images or []
        parts = r.download_parts or []
        eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == r.id).all()
        edp = sum(len(e.download_parts or []) for e in eds)
        ok = bool(r.title) and len(r.description or "") >= 60 and bool(imgs) and (bool(parts) or edp > 0) and (r.steam_appid is not None or "par30games.net" in (r.source_site_url or ""))
        reviewed.append([r.id, r.title, ok, r.steam_appid, len(imgs), len(parts), edp, len(r.description or ""), str(r.status)])
        if ok:
            r.status = "approved"
            if not r.published_at:
                r.published_at = now
            approved.append(r.id)
    log("games_approved", approved)
    log("games_reviewed", reviewed)
    A = M.UserAchievement
    JUNK = ["checkedat", "fetchedat", "count", "gameid", "version", "achieved", "curprogress", "maxprogress", "unlocktime", "miss", "cpu", "platinum", "trophies"]
    log("ach_deleted_junk", db.query(A).filter(func.lower(A.api_name).in_(JUNK)).delete(synchronize_session=False))
    appids = [int(a) for (a,) in db.query(A.appid).distinct().all()]
    titles = {}
    for r in db.query(DL).filter(DL.steam_appid.in_(appids)).all():
        if r.steam_appid and r.title:
            titles[int(r.steam_appid)] = r.title
    missing = [a for a in appids if a not in titles]
    import urllib.request
    import json as _json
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
            for a, name in ex.map(fetch, missing[:80]):
                if name:
                    titles[a] = name
                    got += 1
    log("titles_from_store", got)
    rows = db.query(A).all()
    upd = 0
    for row in rows:
        nm = titles.get(int(row.appid))
        if nm and (not row.game_title or row.game_title.startswith("App ")) and row.game_title != nm:
            row.game_title = nm
            upd += 1
    log("ach_titles_updated", upd)
    try:
        from app.services import achievements as achsvc
        need = {}
        for row in rows:
            if not (row.icon_hash or "").strip():
                need.setdefault(int(row.appid), []).append(row)
        filled = 0
        def fsch(a):
            try:
                return a, achsvc.fetch_schema_icon_hashes(a, api_key="")
            except Exception:
                return a, {}
        addrs = list(need.keys())[:30]
        if addrs:
            with ThreadPoolExecutor(max_workers=6) as ex:
                for a, hashes in ex.map(fsch, addrs):
                    for row in need.get(a, []):
                        h = hashes.get(row.api_name or "")
                        if h and not (row.icon_hash or "").strip():
                            row.icon_hash = h
                            filled += 1
        log("ach_icons_filled", filled)
    except Exception as e:
        log("ach_icons_err", repr(e))
    log("ach_after", [int(db.query(func.count(A.id)).scalar() or 0), int(db.query(func.count(A.id)).filter(A.unlocked.is_(True)).scalar() or 0)])
    try:
        S = M.SteamCrawlerSettings
        row = db.query(S).first()
        if not row:
            row = S()
            db.add(row)
        row.enabled = True
        row.window_start = "00:00"
        row.window_end = "23:59"
        row.max_per_run = 5
        row.delay_seconds = 2.0
        log("crawler_enabled", True)
    except Exception as e:
        log("crawler_err", repr(e))
    try:
        broken = []
        noimg = []
        badparts = []
        arows = db.query(DL).filter(DL.status == "approved").all()
        for r in arows:
            imgs = r.images or []
            if not imgs:
                noimg.append(r.id)
            for u in imgs:
                if isinstance(u, str) and u.startswith("/data/uploads/"):
                    p = os.path.join(up, u[len("/data/uploads/"):])
                    if not os.path.isfile(p):
                        broken.append([r.id, u])
            allp = list(r.download_parts or [])
            for e in db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == r.id).all():
                allp += list(e.download_parts or [])
            for pt in allp:
                if isinstance(pt, dict) and not (pt.get("url") or pt.get("hosted")):
                    badparts.append([r.id, pt.get("label", "")])
        log("audit_no_image", noimg[:40])
        log("audit_broken_local_images", broken[:40])
        log("audit_parts_without_url", badparts[:20])
        log("audit_approved_count", len(arows))
    except Exception as e:
        log("audit_err", repr(e))
    db.commit()
    log("status_counts", dict(((str(s), int(n)) for s, n in db.query(DL.status, func.count(DL.id)).group_by(DL.status).all())))
    print("APPLY2_DONE", flush=True)
finally:
    try:
        db.close()
    except Exception:
        pass
