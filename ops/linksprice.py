import sys, os, json
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

db = SessionLocal()
DL = M.DownloadListing
out = {}
try:
    for lid, price in ((126, 84000), (127, 80000)):
        r = db.get(DL, lid)
        if not r:
            out[str(lid)] = "missing"; continue
        r.price_toman = price
        out[str(lid)] = {"price_toman": price, "status": r.status, "title": (r.title or "")[:40]}
    db.commit()
    out["prices"] = {str(i): getattr(db.get(DL, i), "price_toman", None) for i in (120, 122, 126, 127, 130)}
except Exception as e:
    db.rollback(); out["error"] = str(e)[:300]
finally:
    db.close()
print("PRICES", json.dumps(out, ensure_ascii=False))
