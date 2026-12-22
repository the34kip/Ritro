"""Read-only inspection of live RitroHub DB state for Pally ops."""
import sys, json, os, base64
sys.path.insert(0, "/app")


def cut(v, n=240):
    s = str(v) if v is not None else ""
    return s if len(s) <= n else s[:n] + "..."


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func

    out = {}
    db = SessionLocal()
    try:
        DL = M.DownloadListing
        out["columns"] = [c.name for c in DL.__table__.columns]
        out["models"] = sorted(n for n in dir(M) if n and n[0].isupper())
        out["counts"] = {}
        for st, kind, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
            out["counts"].setdefault(st, {})[kind] = int(n)
        out["total"] = int(db.query(func.count(DL.id)).scalar() or 0)
        out["max_id"] = int(db.query(func.max(DL.id)).scalar() or 0)

        pend = db.query(DL).filter(DL.status == "pending").order_by(DL.id).all()
        items = []
        for r in pend:
            items.append({
                "id": r.id, "kind": r.kind, "title": cut(r.title, 90),
                "src": cut(r.source_site_name, 40), "src_url": cut(r.source_site_url, 90),
                "appid": getattr(r, "steam_appid", None),
                "img": len(r.images or []), "gal": len(getattr(r, "gallery_media", None) or []),
                "parts": len(r.download_parts or []),
                "tags": list(r.tags or []),
                "sum": len(r.summary or ""), "desc": len(r.description or ""), "body": len(r.body or ""),
                "req": bool(r.requirements_min or r.requirements_recommended),
                "ver": cut(r.version, 30), "size": cut(r.file_size_label, 30), "fmt": cut(r.file_format, 20),
                "pw": bool(r.archive_password), "ai": [bool(getattr(r, "ai_declared", None)), bool(getattr(r, "ai_detected", None))],
                "c": cut(getattr(r, "created_at", ""), 19),
            })
        out["pending"] = items

        # editions table if any
        ed_name = next((n for n in ("ListingEdition", "DownloadListingEdition") if hasattr(M, n)), None)
        if ed_name:
            ED = getattr(M, ed_name)
            out["edition_cols"] = [c.name for c in ED.__table__.columns]
            out["editions_total"] = int(db.query(func.count(ED.id)).scalar() or 0)

        # crawler
        try:
            S = M.SteamCrawlerSettings
            row = db.get(S, 1)
            out["crawler_settings"] = None if row is None else {c.name: cut(getattr(row, c.name), 60) for c in S.__table__.columns}
            R = M.SteamCrawlerRun
            runs = db.query(R).order_by(R.id.desc()).limit(5).all()
            out["crawler_runs"] = []
            for r in runs:
                p = r.payload if isinstance(r.payload, dict) else {}
                out["crawler_runs"].append({"id": r.id, "status": r.status, "counts": p.get("counts"),
                                            "current": cut(p.get("current"), 80), "errors": (p.get("errors") or [])[-3:],
                                            "started": cut(getattr(r, "started_at", ""), 19), "finished": cut(getattr(r, "finished_at", ""), 19)})
        except Exception as e:
            out["crawler_err"] = repr(e)

        # auto import state
        try:
            AS = M.AppSetting
            st = db.get(AS, "auto_import_state")
            if st and st.value:
                s = json.loads(st.value)
                out["auto_state"] = {k: cut(s.get(k), 60) for k in ("id", "mode", "status", "running", "stage", "counts", "current", "error", "started_at", "finished_at") if k in s}
                out["auto_state"]["errors"] = (s.get("errors") or [])[-3:]
            mp = db.get(AS, "auto_import_map")
            if mp and mp.value:
                m = json.loads(mp.value)
                out["auto_map"] = {"count": m.get("count"), "matches": len(m.get("matches") or [])}
            rr = db.get(AS, "auto_import_runs")
            if rr and rr.value:
                runs = json.loads(rr.value)
                out["auto_runs"] = [{"id": x.get("id"), "mode": x.get("mode"), "status": x.get("status"), "counts": x.get("counts"), "started_at": cut(x.get("started_at"), 19), "finished_at": cut(x.get("finished_at"), 19)} for x in runs[:5]]
        except Exception as e:
            out["auto_err"] = repr(e)

        # sources
        try:
            SS = M.SourceSite
            out["sources"] = [{"id": s.id, "name": cut(getattr(s, "name", ""), 40), "url": cut(getattr(s, "url", ""), 60), "active": getattr(s, "is_active", None)} for s in db.query(SS).order_by(SS.id).all()]
        except Exception as e:
            out["sources_err"] = repr(e)

        # sample two pending full-ish
        def sample(rid):
            r = db.get(DL, rid)
            if not r:
                return None
            d = {}
            for c in DL.__table__.columns:
                v = getattr(r, c.name)
                if isinstance(v, str):
                    d[c.name] = cut(v, 500)
                elif isinstance(v, list):
                    d[c.name] = [cut(x, 200) if not isinstance(x, dict) else {k: cut(vv, 160) for k, vv in x.items()} for x in v[:6]] + ([f"...(+{len(v)-6})"] if len(v) > 6 else [])
                else:
                    d[c.name] = cut(v, 80)
            return d
        ids = [it["id"] for it in items]
        out["sample_low"] = sample(ids[0]) if ids else None
        out["sample_mid"] = sample(ids[len(ids)//2]) if ids else None
    finally:
        try:
            db.close()
        except Exception:
            pass
    print(json.dumps(out, ensure_ascii=False, default=str))


main()
