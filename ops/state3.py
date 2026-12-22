import sys, json
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import func

db = SessionLocal()
try:
    DL = M.DownloadListing
    for r in db.query(DL).filter(DL.id >= 46).order_by(DL.id).all():
        print(f"L {r.id} {r.status} {r.kind} | {r.title} | src={r.source_site_name} | imgs={len(r.images or [])} gal={len(r.gallery_media or [])} parts={len(r.download_parts or [])} steam={r.steam_appid} ver={r.version} size={r.file_size_label}")
    A = M.UserAchievement
    junk = ["checkedAt", "fetchedAt", "Count", "gameId", "version", "Achieved", "CurProgress", "MaxProgress", "UnlockTime", "miss", "CPU", "platinum", "trophies"]
    print("JUNK", int(db.query(func.count(A.id)).filter(A.api_name.in_(junk)).scalar() or 0),
          int(db.query(func.count(A.id)).filter(A.api_name.in_(junk), A.unlocked.is_(True)).scalar() or 0))
    print("REAL", int(db.query(func.count(A.id)).filter(~A.api_name.in_(junk)).scalar() or 0),
          int(db.query(func.count(A.id)).filter(~A.api_name.in_(junk), A.unlocked.is_(True)).scalar() or 0))
    print("APPIDS", len(db.query(A.appid).distinct().all()))
    print("ACH_COLS", [c.name for c in A.__table__.columns])
    print("ACHSAMP", [(x.appid, x.api_name, x.unlocked, x.game_title) for x in db.query(A).limit(3).all()])
finally:
    db.close()
