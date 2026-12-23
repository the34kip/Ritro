import io, os, sys

ROOT = os.getcwd()
BE = os.path.join(ROOT, "Ritrohub/ritrohub/Ritro_backend/R.i.s.h")

def edit(path, pairs):
    with io.open(path, encoding="utf-8") as f:
        s = f.read()
    for old, new in pairs:
        if old not in s:
            print("ANCHOR MISSING in", path, ":", old[:90].replace("\n", "\\n"))
            sys.exit(1)
        s = s.replace(old, new, 1)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(s)
    print("patched", path)

# 1) normalize_parts keeps the crack/edition group of each part
edit(os.path.join(BE, "app/services/downloads.py"), [
("""            if size_text:
                part["size"] = size_text
        out.append(part)""",
"""            if size_text:
                part["size"] = size_text
        # Group tag for the download list: the crack/edition name (FitGirl, ElAmigos, DODI, RUNE)
        # so the page draws one section per crack with its own parts.
        crack_raw = str(item.get("crack") or item.get("edition") or item.get("group") or "").strip()
        if crack_raw:
            try:
                crack_text = clean_text(crack_raw, field="download_parts", max_length=40)
            except DownloadValidationError:
                crack_text = ""
            if crack_text:
                part["crack"] = crack_text
        out.append(part)"""),
])

# 2) steam_import: companies from Steam appdetails developers/publishers
with io.open(os.path.join(BE, "app/services/steam_import.py"), "a", encoding="utf-8") as f:
    f.write('''\n\ndef steam_company_lookup(appid: int) -> dict:\n    """Steam appdetails developers/publishers for one App ID (empty on failure)."""\n    try:\n        data = fetch_app_details(int(appid))\n    except Exception:\n        return {}\n    if not isinstance(data, dict):\n        return {}\n    return {"developers": data.get("developers") or [], "publishers": data.get("publishers") or []}\n\n\ndef apply_steam_companies(db, listing, appid: int | None = None) -> list[str]:\n    """Record the listing's developer/publisher from Steam appdetails instead of a fixed name."""\n    from app.services import companies as company_service\n    aid = int(appid or getattr(listing, "steam_appid", 0) or 0)\n    if not aid or listing is None:\n        return []\n    lookup = steam_company_lookup(aid)\n    entries = company_service.steam_company_entries(lookup, limit=3) if lookup else []\n    if not entries:\n        return []\n    rows = company_service.ensure_steam_companies(db, entries=entries)\n    if not rows:\n        return []\n    try:\n        company_service.ensure_for_listing(db, listing, company_id=rows[0].id)\n    except Exception:\n        pass\n    listing.companies = [{"name": e.get("name"), "logo": e.get("logo") or "", "url": e.get("url") or ""}\n                         for e in entries if e.get("name")]\n    db.flush()\n    return [str(e.get("name")) for e in entries if e.get("name")]\n''')
print("appended steam_import helpers")

# 3) steam_crawler: fill companies from Steam when the post gave none
edit(os.path.join(BE, "app/api/steam_crawler.py"), [
("""    company_rows = companies.ensure_steam_companies(db, entries=company_entries)\n    return downloads_api._create_listing(db, None, actor, clean, status="pending",\n                                         sources=[source_row],\n                                         company_id=company_rows[0].id if company_rows else None)""",
"""    company_rows = companies.ensure_steam_companies(db, entries=company_entries)\n    row = downloads_api._create_listing(db, None, actor, clean, status="pending",\n                                        sources=[source_row],\n                                        company_id=company_rows[0].id if company_rows else None)\n    try:\n        from app.services import steam_import as _steam_import\n        if row is not None and not getattr(row, "company_id", None):\n            _steam_import.apply_steam_companies(db, row, int(appid))\n    except Exception:\n        pass\n    return row"""),
])

# 4) weekly crawler: parts grouped per crack/edition + companies from Steam appdetails
edit(os.path.join(ROOT, "ops/weekly_crawler.py"), [
("""                        clean_parts = []\n                        for i, p in enumerate(parts[:6], 1):\n                            lab = str(p.get("label") or "دانلود").strip()[:58]\n                            if len(parts) > 1:\n                                lab = f"{lab} ({i})"[:60]\n                            clean_parts.append({"label": lab, "url": str(p["url"])})""",
"""                        groups = [g for g in (page.get("download_groups") or []) if isinstance(g, dict)]\n                        url_group = {}\n                        for g in groups:\n                            gname = str(g.get("crack") or g.get("label") or g.get("version") or "").strip()[:40]\n                            for gu in (g.get("urls") or []):\n                                if gname:\n                                    url_group[str(gu)] = gname\n                        clean_parts = []\n                        for i, p in enumerate(parts[:6], 1):\n                            lab = str(p.get("label") or "دانلود").strip()[:58]\n                            if len(parts) > 1:\n                                lab = f"{lab} ({i})"[:60]\n                            item = {"label": lab, "url": str(p["url"])}\n                            gname = url_group.get(str(p["url"])) or str(p.get("crack") or p.get("group") or "").strip()[:40]\n                            if gname:\n                                item["crack"] = gname\n                            clean_parts.append(item)\n                        comp_entries = []\n                        try:\n                            det = steam_import.fetch_app_details(int(appid)) or {}\n                            from app.services import companies as _companies\n                            comp_entries = _companies.steam_company_entries(\n                                {"developers": det.get("developers") or [], "publishers": det.get("publishers") or []}, limit=3)\n                        except Exception:\n                            comp_entries = []\n                        comp_payload = [{"name": e.get("name"), "logo": e.get("logo") or "", "url": e.get("url") or ""}\n                                        for e in comp_entries if e.get("name")]"""),
("""                            "companies": [], "download_parts": clean_parts,""",
"""                            "companies": comp_payload, "download_parts": clean_parts,"""),
("""                            draft = dl_api._create_listing(db, None, actor, clean, status="pending", sources=[src_row])""",
"""                            draft = dl_api._create_listing(db, None, actor, clean, status="pending", sources=[src_row])\n                            try:\n                                if comp_entries and draft is not None and not getattr(draft, "company_id", None):\n                                    from app.services import companies as _companies\n                                    crow = _companies.ensure_steam_companies(db, entries=comp_entries)\n                                    if crow:\n                                        draft.company_id = crow[0].id\n                                        db.flush()\n                            except Exception:\n                                pass"""),
])

# 5) backfill script for existing approved games
backfill = os.path.join(ROOT, "scripts/backfill_steam_companies.py")
with io.open(backfill, "w", encoding="utf-8") as f:
    f.write('''"""Backfill developer/publisher companies from Steam appdetails for approved games."""\nimport sys\nsys.path.insert(0, "/app")\nfrom app.db.session import SessionLocal\nfrom app import models as M\nfrom app.services import steam_import\n\n\ndef main():\n    db = SessionLocal()\n    try:\n        rows = (db.query(M.DownloadListing)\n                .filter(M.DownloadListing.kind.in_(["game", "featured"]))\n                .filter(M.DownloadListing.status == "approved")\n                .filter(M.DownloadListing.steam_appid.isnot(None))\n                .all())\n        done = 0\n        skipped = 0\n        names = []\n        for row in rows:\n            try:\n                got = steam_import.apply_steam_companies(db, row)\n                if got:\n                    db.commit()\n                    done += 1\n                    names.append("%s:%s" % (row.id, ", ".join(got)))\n                else:\n                    db.rollback()\n                    skipped += 1\n            except Exception:\n                db.rollback()\n                skipped += 1\n        print("BACKFILL_COMPANIES done=%d skipped=%d total=%d" % (done, skipped, len(rows)))\n        print(" | ".join(names[:20]))\n    finally:\n        db.close()\n\n\nif __name__ == "__main__":\n    main()\n''')
print("wrote backfill script")

print("PATCH_OK r125")
