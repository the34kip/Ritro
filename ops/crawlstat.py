import os, sys, json, re
sys.path.insert(0, "/app")
from sqlalchemy import func
from app.db.session import SessionLocal
from app import models as M

BAD = {
    "crack", "کرک", "کرک شده", "fitgirl", "repack", "repack شده", "اورجینال",
    "های", "ویندوز", "windows", "win", "pc", "update", "آپدیت", "آپدیت شده",
    "شامل", "سازگار", "سازگار با", "رایگان", "جدید", "کامل", "نسخه کامل",
    "لینک مستقیم", "مستقیم", "-", "—", ".",
}

def key(v):
    return (v or "").strip().lower().replace("\u200c", " ").replace("  ", " ")

def is_bad(v):
    v = (v or "").strip()
    if not v:
        return False
    if re.search(r"\d", v):
        return False
    return key(v) in BAD

db = SessionLocal()
out = {}
try:
    DL = M.DownloadListing
    LS = M.ListingSource
    SS = M.SourceSite

    r135 = db.get(DL, 135)
    if r135:
        out["listing_135_before"] = {
            "id": 135, "title": r135.title, "status": r135.status,
            "version": r135.version or "", "latest_version": r135.latest_version or "",
            "patch_count": r135.patch_count,
            "body_has_version_line": bool(re.search(r"\n?\s*نسخه:\s*Crack\s*", r135.body or "")),
        }

    changed = []
    rows = db.query(DL).all()
    for r in rows:
        v = (r.version or "").strip()
        lv = (r.latest_version or "").strip()
        bad_v = is_bad(v)
        bad_lv = is_bad(lv)
        if not bad_v and not bad_lv:
            continue
        labels = set()
        if bad_v:
            labels.add(v)
        if bad_lv:
            labels.add(lv)
        body = r.body or ""
        new_body = body
        for lab in labels:
            new_body = re.sub(r"(?m)^\s*نسخه:\s*" + re.escape(lab) + r"\s*$\n?", "", new_body)
        rec = {"id": r.id, "title": (r.title or "")[:60],
               "old_version": v, "old_latest": lv,
               "body_changed": new_body != body}
        if bad_v:
            r.version = ""
        if bad_lv:
            r.latest_version = ""
        if new_body != body:
            r.body = new_body
        changed.append(rec)
    db.commit()

    out["cleaned"] = changed

    r135 = db.get(DL, 135)
    if r135:
        out["listing_135_after"] = {
            "id": 135, "title": r135.title, "status": r135.status,
            "version": r135.version or "", "latest_version": r135.latest_version or "",
            "patch_count": r135.patch_count,
            "body_contains_crack": "Crack" in (r135.body or ""),
            "body_contains_version_line": "نسخه:" in (r135.body or ""),
            "approved": r135.status == "approved",
        }

    # overall counts by status + kind
    counts = {}
    for stt, k, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
        counts.setdefault(str(stt), {})[str(k)] = int(n)
    out["counts"] = counts

    # localization counts by source (listing_sources first, fallback source_id/source_site_name)
    src_names = {s.id: s.name for s in db.query(SS).all()}
    links = {}
    for ls in db.query(LS).all():
        links.setdefault(ls.listing_id, []).append(ls.source_id)
    by_source = {}
    loc_total = 0
    for r in db.query(DL).filter(DL.kind == "localization").all():
        loc_total += 1
        sids = links.get(r.id) or ([r.source_id] if r.source_id else [])
        names = [src_names.get(sid) or ("source#" + str(sid)) for sid in sids]
        if not names:
            names = [r.source_site_name or "(بدون منبع)"]
        for nm in names:
            e = by_source.setdefault(nm, {"approved": 0, "pending": 0, "unpublished": 0, "rejected": 0, "other": 0, "total": 0})
            if r.status in e:
                e[r.status] += 1
            else:
                e["other"] += 1
            e["total"] += 1
    out["localization_total"] = loc_total
    out["localization_approved"] = counts.get("approved", {}).get("localization", 0)
    out["localization_pending"] = counts.get("pending", {}).get("localization", 0)
    out["localization_unpublished"] = counts.get("unpublished", {}).get("localization", 0)
    out["localization_by_source"] = dict(sorted(by_source.items(), key=lambda kv: (-kv[1]["total"], kv[0])))

    # source registry rows for the batch
    out["batch_sources"] = []
    for sid in (9, 14, 24, 10, 12, 13, 21, 18):
        s = db.get(SS, sid)
        if s:
            out["batch_sources"].append({"id": s.id, "name": s.name, "url": s.url, "kind": s.kind, "is_active": bool(getattr(s, "is_active", True))})
    # total listings per kind (all statuses)
    out["all_counts_by_kind"] = {k: int(n) for k, n in db.query(DL.kind, func.count(DL.id)).group_by(DL.kind).all()}
    out["max_id"] = db.query(func.max(DL.id)).scalar()
finally:
    try:
        db.close()
    except Exception:
        pass
print("CRAWLSTAT:" + json.dumps(out, ensure_ascii=False, default=str), flush=True)
