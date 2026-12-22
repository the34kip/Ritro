import os, sys, json, re
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

db = SessionLocal()
try:
    DL = M.DownloadListing
    BAD = {
        "ویندوز", "ویندوزی", "شامل", "سازگار", "کامل", "نسخه", "نسخه کامل", "فارسی ساز",
        "فارسی‌ساز", "فارسیسازی", "دانلود", "لینوکس", "مک", "اندروید", "pc", "windows",
        "win", "crack", "کرک", "کرک شده", "fitgirl", "repack", "repack شده", "اپدیت",
        "update", "آپدیت", "آپدیت شده", "رایگان", "جدید", "جدیدترین", "-", "—", ".",
    }
    SIZE_RE = re.compile(r"^\s*[\d.,]+\s*(gb|mb|kb|گیگ|مگ|مگابایت|گیگابایت)\s*$", re.I)
    changed = []
    seen = []
    rows = db.query(DL).filter(DL.version.isnot(None)).order_by(DL.id).all()
    for r in rows:
        v = (r.version or "").strip()
        if not v:
            continue
        key = v.lower().replace("\u200c", " ")
        is_bad = (key in BAD) or bool(SIZE_RE.match(v))
        # keep real versions: anything with a digit (v1.2, 1.03.1, 1403 MB is handled above) or 'v' prefix
        if is_bad and not re.search(r"\d", v):
            changed.append([r.id, r.kind, r.status, r.title, r.version])
            r.version = ""
        elif SIZE_RE.match(v) and not ("ورژن" in v):
            changed.append([r.id, r.kind, r.status, r.title, r.version])
            r.version = ""
    db.commit()
    for r in db.query(DL).filter(DL.kind.in_(["localization", "mod"])).order_by(DL.id).all():
        seen.append([r.id, r.status, (r.title or "")[:60], r.version or ""])
    print("FIXVER_CHANGED", json.dumps(changed, ensure_ascii=False), flush=True)
    print("FIXVER_N", len(changed), flush=True)
    print("FIXVER_LOC", json.dumps(seen, ensure_ascii=False), flush=True)
finally:
    db.close()
