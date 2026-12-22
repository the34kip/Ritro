import sys, os, json, base64, zlib, re
from collections import Counter, defaultdict
sys.path.insert(0, "/app")
def out(obj):
    s = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(s, 9)).decode("ascii"))
from app.db.session import SessionLocal
from app import models as M
db = SessionLocal()
DL, ED = M.DownloadListing, M.ListingEdition
rows = db.query(DL).order_by(DL.id).all()
eds = db.query(ED).order_by(ED.id).all()
res = {"counts": {}, "watch": {}, "approved": [], "nonapproved": []}
for r in rows:
    res["counts"].setdefault(r.status, Counter())[r.kind] += 1
res["counts"] = {k: dict(v) for k, v in res["counts"].items()}
res["counts_total"] = {k: sum(v.values()) for k, v in res["counts"].items()}
ed_by = defaultdict(list)
for e in eds:
    ed_by[e.listing_id].append({"id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title or "", "version": e.version or "", "size": e.size_label or "", "fmt": e.file_format or "", "pw": e.archive_password or "", "parts": e.download_parts or [], "default": bool(e.is_default)})
for r in rows:
    d = {
        "id": r.id, "slug": r.slug, "title": r.title, "kind": r.kind, "status": r.status,
        "source": r.source_site_name, "source_url": r.source_site_url,
        "version": r.version or "", "latest_version": getattr(r, "latest_version", "") or "",
        "size": r.file_size_label or "", "fmt": r.file_format or "",
        "price": getattr(r, "price_toman", None), "pw": r.archive_password or "",
        "steam_appid": r.steam_appid, "game_listing_id": r.game_listing_id,
        "summary_len": len(r.summary or ""), "summary": (r.summary or "")[:260],
        "body_len": len(r.body or ""),
        "images": [str(x) for x in (r.images or [])],
        "gm": [str((g or {}).get("url") or "") for g in (r.gallery_media or []) if isinstance(g, dict)],
        "parts": r.download_parts or [],
        "editions": ed_by.get(r.id, []),
        "tags": r.tags or [],
        "created": str(r.created_at), "published": str(r.published_at),
    }
    if r.id in (107, 116, 138, 145):
        res["watch"][str(r.id)] = d
    (res["approved"] if r.status == "approved" else res["nonapproved"]).append(d)
db.close()
print("COUNTS", json.dumps(res["counts_total"], ensure_ascii=False))
print("WATCH", json.dumps({k: (v["status"], v["kind"], v["title"], len(v["parts"])) for k, v in res["watch"].items()}, ensure_ascii=False))
issues = defaultdict(list)
size_re = re.compile(r"(\d+([.,]\d+)?\s*(MB|GB|KB|مگابایت|گیگابایت|مگ|گیگ))", re.I)
dup_re = re.compile(r"\(\s*\d+\s*\)\s*\(\s*\d+\s*\)")
for d in res["approved"]:
    imgs = d["images"] + d["gm"]
    if any("steamstatic" in u or "akamaihd" in u for u in imgs): issues["steamstatic"].append(d["id"])
    if any(u.startswith("/data/") for u in imgs): issues["local_img"].append(d["id"])
    if not d["images"]: issues["no_images"].append(d["id"])
    if d["summary_len"] == 0: issues["no_summary"].append(d["id"])
    if d["body_len"] == 0: issues["no_body"].append(d["id"])
    parts = [p for p in d["parts"] if isinstance(p, dict)]
    edparts = [p for e in d["editions"] for p in e["parts"] if isinstance(p, dict)]
    allp = parts + edparts
    if not allp and not d["price"]: issues["no_parts"].append(d["id"])
    if any(dup_re.search(str(p.get("label") or "")) for p in allp): issues["dup_label"].append(d["id"])
    if any(size_re.search(str(p.get("label") or "")) for p in allp): issues["size_in_label"].append(d["id"])
    if d["version"] and size_re.search(d["version"]): issues["size_in_version"].append(d["id"])
    if any(not e["parts"] for e in d["editions"]): issues["zero_edition"].append(d["id"])
    if d["game_listing_id"]: issues["has_game_link"].append(d["id"])
print("ISSUES", json.dumps({k: len(v) for k, v in issues.items()}, ensure_ascii=False))
print("ISSUE_IDS", json.dumps(issues, ensure_ascii=False))
out(res)
