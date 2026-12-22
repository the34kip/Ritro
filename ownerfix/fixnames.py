import os, sys, json, re, base64
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M

IDS = [24, 25, 26, 27, 109, 110, 112, 113, 115]
RENAME = {
    37: ("Goldberg", "Goldberg"),
    38: ("v1.5.1469 - ElAmigos", "v1.5.1469"),
    39: ("v1.4.0 - TENOKE", "v1.4.0"),
    40: ("v1.2.1173.0 - FitGirl", "v1.2.1173.0"),
    43: ("P2P", "P2P"),
    48: ("v29.09.2026 - ElAmigos", "v29.09.2026"),
    49: ("DODI", "DODI"),
    51: ("Update 1.3.0.304818 - TENOKE", "Update 1.3.0.304818"),
    52: ("Goldberg", "Goldberg"),
    53: ("v1.0.5 - ElAmigos", "v1.0.5"),
    54: ("Update 1.20.008.1 - TENOKE", "Update 1.20.008.1"),
    55: ("Update 1.0.10.0 - RUNE", "Update 1.0.10.0"),
    57: ("v1.0.10.0 - P2P", "v1.0.10.0"),
}
CRACKS = [("goldberg", "Goldberg"), ("fitgirl", "FitGirl"), ("elamigos", "ElAmigos"), ("tenoke", "TENOKE"), ("rune", "RUNE"), ("p2p", "P2P"), ("dodi", "DODI"), ("artifact", "ARTIFACT")]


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
    for k, v in CRACKS:
        if k in l:
            return v
    return ""


def clean_title(t):
    raw = (t or "").strip()
    t = re.sub(r"[._]+", " ", raw)
    t = re.sub(r"-par30\S*$", "", t, flags=re.I).strip()
    low = t.lower()
    if "crack only" in low:
        c = crack_of(raw) or "ARTIFACT"
        return "Crack Only - " + c, "Crack"
    if "update" in low:
        m = re.search(r"(?:update\s+)?(v?\d[\d.]*)", t, re.I)
        ver = m.group(1) if m else ""
        c = crack_of(raw)
        return ("Update " + ver + (" - " + c if c else "")).strip(), ("Update " + ver).strip()
    c = crack_of(raw)
    if c == "ARTIFACT" and "deluxe" in low:
        return "Deluxe Edition - ARTIFACT", "Deluxe Edition"
    if c:
        return c, c
    return raw[:120], raw[:40]


def slug_like(t):
    t = (t or "").strip()
    if t in ("Deluxe Edition - ARTIFACT", "Crack Only - ARTIFACT"):
        return False
    if "." in t:
        return True
    return bool(re.match(r"^[a-z0-9._-]+$", t)) and len(t) > 12 and " " not in t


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
    for lid in IDS:
        res = {"id": lid, "changes": []}
        eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).order_by(M.ListingEdition.id).all()
        for e in eds:
            title = (e.title or "").strip()
            if e.id in RENAME:
                nt, nv = RENAME[e.id]
            elif slug_like(title):
                nt, nv = clean_title(title)
            else:
                continue
            res["changes"].append({"ed": e.id, "from": title, "to": nt, "ver": nv})
            if apply_on:
                e.title = nt[:120]
                e.version = nv[:40]
                if e.id != 44:
                    e.download_parts = relabel(e.download_parts, nt)
        if apply_on:
            db.commit()
        emit("RESULT", res)
    print("FIX_DONE", apply_on, flush=True)
finally:
    db.close()
