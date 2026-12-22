"""Light review dump for RitroHub game listings + image health (Pally ops)."""
import sys, json, os, io, base64, zlib, socket, urllib.request, urllib.error, concurrent.futures
sys.path.insert(0, "/app")
socket.setdefaulttimeout(8)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def cut(v, n=1200):
    s = str(v) if v is not None else ""
    return s if len(s) <= n else s[:n] + f"...(+{len(s)-n})"


def img_probe(url):
    out = {"u": url}
    try:
        if isinstance(url, str) and url.startswith("/"):
            cands = ["/app/site" + url, "/app/site/static" + url, "/app/site/data/" + url[len("/data/"):] if url.startswith("/data/") else "/app/site" + url]
            found = next((p for p in cands if os.path.isfile(p)), None)
            out["local"] = True
            if not found:
                out.update(ok=False, err="local_missing")
                return out
            f = open(found, "rb")
            data = f.read(65536)
            out["size"] = os.path.getsize(found)
            f.close()
        else:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                out["status"] = resp.status
                out["ct"] = (resp.headers.get("Content-Type") or "")[:40]
                out["len"] = resp.headers.get("Content-Length")
                data = resp.read(65536)
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            out["fmt"] = im.format
            out["wh"] = list(im.size)
            out["ok"] = True
        except Exception as exc:
            out["ok"] = False
            out["err"] = "not_image:" + type(exc).__name__
    except urllib.error.HTTPError as exc:
        out.update(ok=False, status=exc.code, err="http")
    except Exception as exc:
        out.update(ok=False, err=type(exc).__name__ + ":" + str(exc)[:60])
    return out


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func
    db = SessionLocal()
    out = {}
    try:
        DL = M.DownloadListing
        counts = {}
        for st, kind, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
            counts.setdefault(st, {})[kind] = int(n)
        out["counts"] = counts

        cols = [DL.id, DL.status, DL.kind, DL.slug, DL.title, DL.summary, DL.description,
                func.left(DL.body, 2600).label("body"),
                DL.source_site_name, DL.source_site_url, DL.images, DL.gallery_media, DL.download_parts,
                DL.tags, DL.company_id, DL.companies, DL.steam_appid, DL.version, DL.file_size_label,
                DL.file_format, DL.archive_password, func.left(DL.requirements_min, 500).label("req_min"),
                func.left(DL.requirements_recommended, 500).label("req_rec"), DL.moderation_note,
                DL.created_at, DL.contributor_name, DL.contributor_id, DL.video_url, DL.ai_declared,
                DL.ai_detected, DL.is_adult, DL.view_count, DL.download_count]
        rows = db.execute(db.query(*cols).order_by(DL.id).statement).all()
        names = [c.name if hasattr(c, "name") else str(c) for c in cols]
        recs = [dict(zip(names, r)) for r in rows]

        eds = {}
        for e in db.query(M.ListingEdition).order_by(M.ListingEdition.listing_id, M.ListingEdition.sort_order, M.ListingEdition.id).all():
            eds.setdefault(e.listing_id, []).append({
                "id": e.id, "kind": e.kind, "platform": e.platform, "title": cut(e.title, 80),
                "version": cut(e.version, 40), "size": cut(e.size_label, 40), "fmt": e.file_format,
                "notes": cut(e.notes, 120), "parts": len(e.download_parts or []),
                "parts_list": [{"label": cut(p.get("label"), 60), "url": cut(p.get("url"), 150)} for p in (e.download_parts or [])][:30],
                "pw": bool(e.archive_password), "default": bool(e.is_default),
            })
        ls = {}
        for x in db.query(M.ListingSource).all():
            ls.setdefault(x.listing_id, []).append(x.source_id)
        srcmap = {s.id: s.name for s in db.query(M.SourceSite).all()}
        comp = {c.id: {"id": c.id, "name": c.name, "logo": cut(c.logo, 160), "url": cut(c.url, 160)} for c in db.query(M.Company).all()}

        game_recs = [r for r in recs if r["kind"] == "game" or 24 <= r["id"] <= 32]
        uniq = []
        seen = set()
        for r in game_recs:
            for u in (r.get("images") or []):
                if isinstance(u, str) and u and u not in seen:
                    seen.add(u); uniq.append(u)
            for g in (r.get("gallery_media") or []):
                if isinstance(g, dict) and g.get("kind") != "video" and g.get("url") and g["url"] not in seen:
                    seen.add(g["url"]); uniq.append(g["url"])
        probes = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            futs = {ex.submit(img_probe, u): u for u in uniq}
            for fut in concurrent.futures.as_completed(futs):
                res = fut.result()
                probes[futs[fut]] = res
        out["probe_total"] = len(probes)
        out["probe_bad"] = {k: v for k, v in probes.items() if not v.get("ok")}
        out["probe_local"] = sum(1 for v in probes.values() if v.get("local"))

        def pack(r):
            d = {
                "id": r["id"], "status": r["status"], "kind": r["kind"], "slug": r["slug"], "title": cut(r["title"], 130),
                "src": cut(r["source_site_name"], 60), "src_url": cut(r["source_site_url"], 140),
                "src_ids": ls.get(r["id"], []), "src_names": [srcmap.get(i, str(i)) for i in ls.get(r["id"], [])],
                "appid": r["steam_appid"], "version": cut(r["version"], 40), "size": cut(r["file_size_label"], 40),
                "fmt": r["file_format"], "pw": r["archive_password"] or "", "tags": list(r["tags"] or []),
                "company_id": r["company_id"], "company": comp.get(r["company_id"]) if r["company_id"] else None,
                "companies": r["companies"] or [],
                "images": [{"u": cut(u, 180), "ok": probes.get(u, {}).get("ok"), "err": probes.get(u, {}).get("err"), "local": probes.get(u, {}).get("local"), "wh": probes.get(u, {}).get("wh"), "ct": probes.get(u, {}).get("ct")} for u in (r["images"] or [])],
                "gallery_media": [{"kind": g.get("kind"), "url": cut(g.get("url"), 170) if isinstance(g, dict) else cut(g, 100),
                                   "ok": probes.get(g.get("url"), {}).get("ok") if isinstance(g, dict) else None,
                                   "orient": g.get("orientation") if isinstance(g, dict) else None,
                                   "title": cut(g.get("title"), 40) if isinstance(g, dict) else None} for g in (r.get("gallery_media") or [])][:15],
                "parts_n": len(r["download_parts"] or []),
                "parts": [{"label": cut(p.get("label"), 60), "url": cut(p.get("url"), 180)} for p in (r["download_parts"] or [])][:35],
                "eds": eds.get(r["id"], []),
                "sum": len(r["summary"] or ""), "desc": len(r["description"] or ""), "body": len(r["body"] or ""),
                "req": bool(r["req_min"] or r["req_rec"]),
                "ai": [bool(r["ai_declared"]), bool(r["ai_detected"])],
                "adult": bool(r["is_adult"]), "views": r["view_count"] or 0, "dls": r["download_count"] or 0,
                "summary": r["summary"] or "", "description": r["description"] or "", "body": r["body"] or "",
                "req_min": r["req_min"] or "", "req_rec": r["req_rec"] or "",
                "moderation_note": cut(r["moderation_note"], 200), "created": cut(r["created_at"], 19),
                "contributor": cut(r["contributor_name"], 60), "video": cut(r["video_url"], 100),
            }
            return d

        out["games"] = [pack(r) for r in game_recs]
        out["others"] = [{"id": r["id"], "status": r["status"], "kind": r["kind"], "title": cut(r["title"], 90),
                          "img_n": len(r["images"] or []), "img0": cut((r["images"] or [""])[0], 160),
                          "parts_n": len(r["download_parts"] or []), "eds_n": len(eds.get(r["id"], []))}
                         for r in recs if r not in game_recs]
        try:
            AS = M.AppSetting
            for key in ("auto_import_state", "auto_import_runs"):
                row = db.get(AS, key)
                if row and row.value:
                    out[key] = cut(row.value, 1400)
            S = M.SteamCrawlerSettings
            cs = db.get(S, 1)
            out["crawler_settings"] = None if cs is None else {c.name: cut(getattr(cs, c.name), 80) for c in S.__table__.columns}
        except Exception as exc:
            out["state_err"] = repr(exc)
    finally:
        try:
            db.close()
        except Exception:
            pass
    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"))


main()
