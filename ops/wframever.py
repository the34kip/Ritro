import json, sys, urllib.request
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

IDS = [108, 114, 118, 137, 138, 143, 144, 145, 146, 147, 162]


def api(lid):
    try:
        r = urllib.request.urlopen("http://127.0.0.1:8010/api/listings/%d" % lid, timeout=10)
        d = json.loads(r.read().decode())
        l = d.get("listing") or d
        parts = l.get("download_parts") or []
        eds = []
        for e in (l.get("editions") or []):
            ep = e.get("download_parts") or []
            eds.append({
                "title": e.get("title"), "version": e.get("version"), "size": e.get("size_label"),
                "parts": e.get("parts_count"), "default": e.get("is_default"),
                "p1": (ep[0].get("label") if ep else None),
                "p1s": (ep[0].get("size") if ep else None),
                "plast": (ep[-1].get("label") if ep else None),
                "plasts": (ep[-1].get("size") if ep else None),
                "with_size": sum(1 for p in ep if p.get("size")),
            })
        return {
            "status": l.get("status"), "version": l.get("version"), "parts_count": l.get("parts_count"),
            "parts_with_size": sum(1 for p in parts if p.get("size")),
            "first_parts": [[p.get("label"), p.get("size")] for p in parts[:2]],
            "editions": eds,
        }
    except Exception as exc:
        return {"error": str(exc)}


db = SessionLocal()
for lid in IDS:
    out = {"id": lid}
    row = db.get(M.DownloadListing, lid)
    if row:
        ps = [p for p in (row.download_parts or []) if isinstance(p, dict)]
        out["db"] = {"status": row.status, "version": row.version, "parts": len(ps),
                     "with_size": sum(1 for p in ps if p.get("size")),
                     "first": [[p.get("label"), p.get("size")] for p in ps[:2]]}
    out["live"] = api(lid)
    print("VERIFY " + json.dumps(out, ensure_ascii=False), flush=True)
print("VERIFY_DONE", flush=True)
