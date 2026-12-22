import os, sys, json, re, urllib.parse
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

FIX = {
    24: (2665680, ["NANOO"]),
    25: (3654560, ["PopCap Games", "Electronic Arts"]),
    26: (2738170, ["Midgar Studio", "Nacon"]),
    27: (5219010, ["Tinogames Inc."]),
    109: (4084710, ["Ubisoft"]),
    110: (1392860, ["Supermassive Games", "Bandai Namco Entertainment"]),
    112: (1805110, ["Cyberwave", "rokaplay", "Metaroot"]),
    113: (1647310, ["Tracer Studio", "LING YUN CO.,LTD.", "Gamersky Games"]),
    115: (1166940, ["Reuben Games"]),
}


def emit(tag, obj):
    print("OFX " + tag + " " + json.dumps(obj, ensure_ascii=False, default=str), flush=True)


def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:70]
    return s or "company"


def find_company(db, name):
    low = (name or "").strip().lower()
    for c in db.query(M.Company).all():
        if (c.name or "").strip().lower() == low:
            return c
    return None


def ensure(db, name, logo):
    c = find_company(db, name)
    if c:
        if logo and not (c.logo or "").strip():
            c.logo = logo
        return c
    base = slugify(name)
    slug = base
    n = 2
    while db.query(M.Company).filter(M.Company.slug == slug).first():
        slug = base + "-" + str(n)
        n += 1
    c = M.Company(
        slug=slug,
        name=name,
        name_en=None,
        logo=(logo or None),
        url="https://store.steampowered.com/search/?developer=" + urllib.parse.quote(name),
    )
    db.add(c)
    db.flush()
    return c


db = SessionLocal()
try:
    for lid, (appid, names) in FIX.items():
        try:
            r = db.get(M.DownloadListing, lid)
            if not r:
                emit("RESULT", {"id": lid, "missing": True})
                continue
            logo0 = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/%d/header.jpg" % int(appid)
            rows = [ensure(db, names[0], logo0)]
            for nm in names[1:]:
                rows.append(ensure(db, nm, ""))
            r.company_id = rows[0].id
            r.companies = [{"name": c.name, "logo": c.logo or ""} for c in rows[:3]]
            db.commit()
            emit("RESULT", {
                "id": lid,
                "title": r.title,
                "company": rows[0].name,
                "company_id": rows[0].id,
                "companies": [c.name for c in rows[:3]],
            })
        except Exception as exc:
            db.rollback()
            emit("RESULT", {"id": lid, "error": type(exc).__name__ + ":" + str(exc)[:140]})
    emit("DONE", True)
finally:
    db.close()
