import sys, os, json, re, base64
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
FA = "۰۱۲۳۴۵۶۷۸۹"
def fa(n): return "".join(FA[int(c)] for c in str(n))
SIZE_RE = re.compile(r"\s*[-–—]?\s*\d+([.,]\d+)?\s*(MB|GB|KB|مگابایت|گیگابایت|مگ|گیگ)\s*$", re.I)
def clean_ver(v):
    v = (v or "").strip()
    return SIZE_RE.sub("", v).strip()
def group_of(label):
    s = str(label or "")
    s = re.sub(r"\(\s*\d+\s*\)", "", s)
    s = re.sub(r"^.*?دانلود\s+", "", s)
    s = s.strip(" -–—")
    return SIZE_RE.sub("", s).strip(" -–—") or "دانلود"
db = SessionLocal()
DL = M.DownloadListing
changed = {}
try:
    for lid in (108, 111, 114, 162):
        r = db.get(DL, lid)
        if not r: continue
        parts = [p for p in (r.download_parts or []) if isinstance(p, dict)]
        if not parts: continue
        groups = [group_of(p.get("label")) for p in parts]
        multi = len(set(groups)) > 1
        counters = {}
        newparts = []
        for p, g in zip(parts, groups):
            counters[g] = counters.get(g, 0) + 1
            k = counters[g]
            label = (f"{g} — پارت {fa(k)}" if multi else f"پارت {fa(k)}")
            newparts.append({**p, "label": label})
        old_v = r.version or ""
        r.version = clean_ver(old_v)
        if r.latest_version: r.latest_version = clean_ver(r.latest_version)
        r.download_parts = newparts
        changed[lid] = {"version": [old_v, r.version], "parts": [len(parts), newparts[0]["label"], newparts[-1]["label"]]}
    for lid in (124, 125, 126, 127, 129, 139, 140):
        r = db.get(DL, lid)
        if not r or not (r.source_site_url or "").startswith("http"): continue
        old = [str(p.get("url")) for p in (r.download_parts or []) if isinstance(p, dict)]
        name = (r.source_site_name or "منبع").strip()
        r.download_parts = [{"label": f"{name}: صفحه دانلود در منبع", "url": r.source_site_url.strip(), "hosted": False}]
        changed[lid] = {"parts_replaced": len(old), "new_url": r.source_site_url[:120], "dropped_hosts": sorted({u.split('/')[2] for u in old if '://' in u})}
    db.commit()
    try:
        from sqlalchemy import text
        has_col = db.execute(text("select count(*) from information_schema.columns where table_name='download_listings' and column_name='price_toman'")).scalar()
        if has_col:
            for lid in (120, 122):
                r = db.get(DL, lid)
                if r and not getattr(r, "price_toman", None):
                    r.price_toman = 65000
                    changed[lid] = {"price_toman": 65000}
            db.commit()
        else:
            changed["_price"] = "no price_toman column yet (migration 0081 pending)"
    except Exception as e:
        db.rollback(); changed["_price_err"] = str(e)[:120]
    print("FIXAPPLIED", json.dumps(changed, ensure_ascii=False))
except Exception as e:
    db.rollback()
    import traceback; print("FIXERR", traceback.format_exc()[-600:])
finally:
    db.close()
