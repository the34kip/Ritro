"""Ops helper for the Steam crawler fix (run in the API container).

Mode comes from ARG_B64 as JSON {"mode": "..."} or plain text.
"""
import base64
import json
import os
import sys

sys.path.insert(0, os.getcwd())


def arg():
    raw = os.environ.get("ARG_B64", "")
    try:
        text = base64.b64decode(raw).decode("utf-8") if raw else ""
    except Exception:
        text = raw
    if not text:
        return {}
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {"value": data}
    except Exception:
        return {"value": text}


def b64out(obj):
    print("B64:" + base64.b64encode(json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")).decode("ascii"), flush=True)


def inspect():
    from sqlalchemy import text
    from app.db.session import SessionLocal
    from app import models as M
    from app.services import steam_sync

    db = SessionLocal()
    out = {}
    try:
        s = db.get(M.SteamCrawlerSettings, 1)
        out["settings"] = None if s is None else {c.name: str(getattr(s, c.name)) for c in M.SteamCrawlerSettings.__table__.columns}
        out["runs"] = []
        for r in db.query(M.SteamCrawlerRun).order_by(M.SteamCrawlerRun.id.desc()).limit(5):
            p = r.payload if isinstance(r.payload, dict) else {}
            out["runs"].append({"id": r.id, "status": r.status, "started": str(r.started_at),
                                "finished": str(r.finished_at), "counts": p.get("counts"),
                                "errors": p.get("errors"), "items": p.get("items"),
                                "sites": p.get("sites"), "trigger": p.get("trigger")})
        lengths = {}
        for table, col in (("download_listings", "title"), ("download_listings", "source_site_name"),
                           ("listing_editions", "title"), ("companies", "name"), ("download_listings", "version")):
            try:
                v = db.execute(text(
                    "select character_maximum_length from information_schema.columns "
                    "where table_name=:t and column_name=:c"), {"t": table, "c": col}).scalar()
                lengths[f"{table}.{col}"] = v
            except Exception as exc:
                lengths[f"{table}.{col}"] = f"err {exc}"
        out["column_lengths"] = lengths

        drafts = {}
        for lid in (116, 117, 118):
            r = db.get(M.DownloadListing, lid)
            if not r:
                continue
            eds = (db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid)
                     .order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all())
            comp = db.get(M.Company, r.company_id) if r.company_id else None
            srcs = db.query(M.ListingSource).filter(M.ListingSource.listing_id == lid).all()
            parts = list(r.download_parts or [])
            labels = [str((p or {}).get("label") or "") for p in parts if isinstance(p, dict)]
            desc = r.description or ""
            body = r.body or ""
            drafts[lid] = {
                "title": r.title, "title_len": len(r.title or ""), "slug": r.slug, "status": r.status,
                "kind": r.kind, "summary": r.summary, "description": desc[:1500],
                "description_len": len(desc), "body": body[:2500], "body_len": len(body),
                "mojibake": ("Ø" in desc or "Ù" in desc or "Ø" in body or "Ù" in body),
                "requirements_min": (r.requirements_min or "")[:1500],
                "requirements_recommended": (r.requirements_recommended or "")[:1500],
                "version": r.version, "file_size_label": r.file_size_label,
                "file_format": r.file_format, "archive_password": r.archive_password,
                "steam_appid": r.steam_appid, "tags": list(r.tags or []),
                "companies_json": r.companies,
                "company": None if not comp else {"id": comp.id, "name": comp.name, "logo": comp.logo, "url": comp.url},
                "source_site_name": r.source_site_name, "source_site_url": r.source_site_url,
                "images": list(r.images or []), "gallery_media": list(r.gallery_media or [])[:8],
                "parts_count": len(parts),
                "labels_sample": labels[:15],
                "labels_all": labels if len(labels) <= 60 else labels[:60],
                "max_label_len": max([len(x) for x in labels] or [0]),
                "labels_over_60": [x for x in labels if len(x) > 60],
                "dup_labels": len(labels) - len(set(labels)),
                "editions_count": len(eds),
                "editions": [{"id": e.id, "title": e.title, "platform": e.platform, "kind": e.kind,
                              "version": e.version, "size": e.size_label, "parts": len(e.download_parts or []),
                              "is_default": e.is_default} for e in eds],
                "sources": [s.source_id for s in srcs],
                "created_at": str(r.created_at),
            }
        out["drafts"] = drafts
        try:
            lists = steam_sync.latest_lists(db)
            out["steam_lists"] = {k: len(v or []) for k, v in (lists or {}).items() if isinstance(v, list)}
        except Exception as exc:
            out["steam_lists_err"] = repr(exc)
        out["editions_total"] = int(db.query(__import__("sqlalchemy").func.count(M.ListingEdition.id)).scalar() or 0)
    finally:
        db.close()
    b64out(out)


def main():
    a = arg()
    mode = a.get("mode") or "inspect"
    if mode == "inspect":
        inspect()
    else:
        b64out({"error": f"unknown mode {mode}"})


main()
