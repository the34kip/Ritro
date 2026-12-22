import os, sys, json, re, base64
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

ED_IDS = [58, 60, 61, 62]

def arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()

apply_on = (arg() or "dry") == "apply"

def emit(tag, obj):
    print("OFD " + tag + " " + json.dumps(obj, ensure_ascii=False, default=str), flush=True)

def crack_of(t):
    l = t.lower()
    for k in ("tenoke", "goldberg", "fitgirl", "elamigos", "rune", "p2p", "dodi", "artifact"):
        if k in l:
            return {"tenoke": "TENOKE", "goldberg": "Goldberg", "fitgirl": "FitGirl", "elamigos": "ElAmigos", "rune": "RUNE", "p2p": "P2P", "dodi": "DODI", "artifact": "ARTIFACT"}[k]
    return ""

def title_for(e):
    parts = e.download_parts or []
    name = ""
    if parts:
        u = str((parts[0] or {}).get("url") or "")
        name = u.split("?")[0].rsplit("/", 1)[-1]
    low = name.lower()
    ver = ""
    m = re.search(r"update[._-]?v?(\d[\d.]*)", low)
    if m:
        ver = m.group(1).rstrip(".")
    c = crack_of(low) or ""
    if ver:
        return ("Update " + ver + (" - " + c if c else "")).strip(), ("Update " + ver).strip()
    return ("Update" + (" - " + c if c else "")), "Update"

def relabel(parts, title):
    total = len(parts or [])
    out = []
    for i, p in enumerate(parts or [], 1):
        q = dict(p) if isinstance(p, dict) else {"url": str(p)}
        q["label"] = (title if total == 1 else "%s (%d)" % (title, i))[:60]
        out.append(q)
    return out

db = SessionLocal()
try:
    res = []
    for eid in ED_IDS:
        e = db.get(M.ListingEdition, eid)
        if not e:
            res.append({"ed": eid, "missing": True}); continue
        nt, nv = title_for(e)
        res.append({"ed": eid, "from": e.title, "to": nt, "ver": nv})
        if apply_on:
            e.title = nt[:120]
            e.version = nv[:40]
            e.download_parts = relabel(e.download_parts, nt)
    if apply_on:
        db.commit()
    emit("RESULT", res)
    print("FIX2_DONE", apply_on, flush=True)
finally:
    db.close()
