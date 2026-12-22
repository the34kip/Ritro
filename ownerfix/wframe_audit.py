import os, sys, json, base64, re
sys.path.insert(0, "/app")


def _arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def main():
    from app.db.session import SessionLocal
    from app import models as M
    db = SessionLocal()
    out = {}
    try:
        rows = db.query(M.DownloadListing).filter(M.DownloadListing.title.ilike("%warframe%")).all()
        wf = []
        for r in rows:
            eds = db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == r.id).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all()
            wf.append({
                "id": r.id, "title": r.title, "slug": r.slug, "status": r.status, "kind": r.kind,
                "version": r.version, "file_size_label": r.file_size_label, "file_format": r.file_format,
                "source_site_name": r.source_site_name, "source_site_url": r.source_site_url,
                "download_parts": r.download_parts, "archive_password": r.archive_password,
                "editions": [{
                    "id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title,
                    "version": e.version, "size_label": e.size_label, "file_format": e.file_format,
                    "is_default": e.is_default, "archive_password": e.archive_password,
                    "download_parts": e.download_parts,
                } for e in eds],
            })
        out["warframe"] = wf

        dbl = re.compile(r"\(\s*(\d+)\s*\)\s*\(\s*\1\s*\)")
        sized = re.compile(r"\b\d+(?:\.\d+)?\s*(?:MB|GB|KB)\b", re.I)
        total = 0
        stats = {"listings": 0, "part_labels_total": 0, "double_num": 0, "with_size": 0,
                 "with_download_word": 0, "sample_double": [], "sample_size": []}
        all_rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
        doubles = []
        for r in all_rows:
            total += 1
            for kind_tag, parts in (("listing", r.download_parts or []),):
                for p in parts:
                    if not isinstance(p, dict):
                        continue
                    label = str(p.get("label") or "")
                    stats["part_labels_total"] += 1
                    if dbl.search(label):
                        stats["double_num"] += 1
                        doubles.append((int(r.id), "listing", label))
                        if len(stats["sample_double"]) < 30:
                            stats["sample_double"].append([r.id, label])
                    if sized.search(label):
                        stats["with_size"] += 1
                        if len(stats["sample_size"]) < 30:
                            stats["sample_size"].append([r.id, label])
                    if "دانلود" in label:
                        stats["with_download_word"] += 1
        ed_total = 0
        ed_double = 0
        ed_size = 0
        for e in db.query(M.ListingEdition).all():
            for p in (e.download_parts or []):
                if not isinstance(p, dict):
                    continue
                ed_total += 1
                label = str(p.get("label") or "")
                if dbl.search(label):
                    ed_double += 1
                    doubles.append((int(e.listing_id), "edition:%s" % e.id, label))
                if sized.search(label):
                    ed_size += 1
        stats["listings"] = total
        stats["edition_part_labels_total"] = ed_total
        stats["edition_double_num"] = ed_double
        stats["edition_with_size"] = ed_size
        stats["double_listing_ids"] = sorted(set(x[0] for x in doubles))[:200]
        stats["double_count_all"] = len(doubles)
        out["scan"] = stats

        out["steam_appid_count"] = sum(1 for r in all_rows if getattr(r, "steam_appid", None))
        out["editions_total"] = db.query(M.ListingEdition).count()
        out["listings_with_editions"] = len(set(x[0] for x in db.query(M.ListingEdition.listing_id).all()))
    finally:
        db.close()
    print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:60000])


main()
