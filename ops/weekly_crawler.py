"""Weekly RitroHub crawler orchestrator (runs inside ritro1-api-1 container).

Phases (all idempotent, dry_run only reports):
  1 steam_sync  : Steam most-played / top-sellers / new releases -> steam_rank + AppIDs
  2 appid_fix   : fill missing steam_appid from /app/<id> links or verified Steam title match
  3 art         : cover/hero/logo/screenshots -> the34kip/ritro-images (jsDelivr) + listing images
  4 health      : every download link probed; approved listings with no live link -> unpublished
  5 sources     : crawlsrc crawl of active web source sites (فارسی‌ساز / mod), verified links only
  6 new games   : Steam popular games not on the site yet -> Iranian sites -> pending draft (live link only)
  7 tags        : bilingual dupes merged (Indie/ایندی), unused tags purged

ARG (JSON via WEEKLY_ARG_B64): {"dry_run":true,"max_new_games":6,"max_sources":8,
  "max_per_source":4,"art_limit":12,"budget":2100,"skip":[]}
Prints WEEKLY_JSON:<json> at the end.
"""
import os, sys, io, re, json, gzip, base64, time, threading, importlib.util, urllib.request, urllib.error, urllib.parse
import concurrent.futures as cf

sys.path.insert(0, "/app")
T0 = time.time()
ARGS = {}
if os.environ.get("WEEKLY_ARG_B64"):
    try:
        ARGS = json.loads(base64.b64decode(os.environ["WEEKLY_ARG_B64"]).decode("utf-8"))
    except Exception:
        ARGS = {}
DRY = bool(ARGS.get("dry_run", True))
BUDGET = float(ARGS.get("budget") or 2100)
DEADLINE = T0 + BUDGET
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
STEAM_TH = (time.time() - 1) - 3600 * 12


def left(need=30):
    return time.time() < DEADLINE - need


def http_get(url, timeout=12, limit=400000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "fa,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(limit), (r.headers.get("Content-Type") or ""), (r.geturl() or url)
    except Exception:
        return None, "", url


def probe_live(url, timeout=8):
    try:
        from app.services import link_check
        fn = getattr(link_check, "probe_link", None)
        if fn:
            res = fn(url, timeout=timeout)
            return bool(res.get("ok")), res
    except Exception:
        pass
    text = str(url or "").strip()
    if not text.startswith(("http://", "https://")):
        return False, {"status": 0}
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-2047"})):
        try:
            req = urllib.request.Request(text, method=method, headers={"User-Agent": UA, "Accept": "*/*", **extra})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                st = int(getattr(r, "status", 200) or 200)
                final = (r.geturl() or text).lower()
                if 200 <= st < 400 and not any(x in final for x in ("/login", "signin", "/cart", "checkout", "my-account")):
                    return True, {"status": st}
        except Exception:
            continue
    return False, {"status": 0}


def parts_of(row, eds_map):
    out = []
    for p in (row.download_parts or []):
        if isinstance(p, dict) and p.get("url"):
            out.append(str(p["url"]))
    for e in eds_map.get(row.id, []):
        for p in (e.download_parts or []):
            if isinstance(p, dict) and p.get("url"):
                out.append(str(p["url"]))
    return out


def load_crawlsrc():
    for cand in ("/tmp/crawlsrc.py", os.path.join(os.path.dirname(os.path.abspath(__file__)), "crawlsrc.py")):
        if os.path.isfile(cand):
            spec = importlib.util.spec_from_file_location("crawlsrc_weekly", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def appid_from_url(url):
    m = re.search(r"(?:store\.steampowered\.com|steamcommunity\.com|s\.team)/(?:app|apps)/(\d{2,9})", str(url or ""), re.I)
    return int(m.group(1)) if m else 0


def steam_art_urls(appid, lookup):
    from app.services import steam_import
    art = {}
    try:
        art = steam_import.artwork_urls(int(appid), lookup or {}) or {}
    except Exception:
        art = {}
    cover = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900_2x.jpg"
    cands = [cover,
             f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
             f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg"]
    try:
        cands += [c for c in steam_import.cover_candidates(int(appid), lookup or {}) if isinstance(c, str)]
    except Exception:
        pass
    hero = art.get("banner_url") or f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_hero.jpg"
    logo = art.get("logo_url") or f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/logo.png"
    shots = [str(s) for s in ((lookup or {}).get("screenshots") or []) if str(s).startswith("http")][:6]
    return {"covers": list(dict.fromkeys(cands)), "hero": hero, "logo": logo, "shots": shots}


def to_webp_bytes(raw, max_w=0):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw)); im.load()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (0, 0, 0)); bg.paste(im, mask=im.split()[-1]); im = bg
        else:
            im = im.convert("RGB")
        if max_w and im.width > max_w:
            im = im.resize((max_w, max(1, round(im.height * max_w / im.width))), Image.LANCZOS)
        out = io.BytesIO(); im.save(out, "WEBP", quality=86, method=4)
        return out.getvalue()
    except Exception:
        return b""


def run():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func
    from app.services import steam_sync, steam_import, steam_crawl, link_import, tags as tags_svc
    from app.services import downloads as dl_svc, github_images, par30_steam_map
    from app.services.sources import resolve_or_create_source
    from app.api import downloads as dl_api
    import app.services.link_check as link_check

    out = {"dry_run": DRY, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "errors": [], "phases": {}}
    skip = set(ARGS.get("skip") or [])
    db = SessionLocal()
    try:
        actor = db.query(M.User).filter(func.lower(M.User.username) == "pally").first() or db.query(M.User).filter(M.User.role.in_(("owner", "admin"))).order_by(M.User.id.asc()).first()
        if DRY and actor is None:
            out["errors"].append("no actor (dry ok)")
        eds_map = {}
        for e in db.query(M.ListingEdition).all():
            eds_map.setdefault(e.listing_id, []).append(e)
        counts_now = {}
        for stt, k, n in db.query(M.DownloadListing.status, M.DownloadListing.kind, func.count(M.DownloadListing.id)).group_by(M.DownloadListing.status, M.DownloadListing.kind).all():
            counts_now.setdefault(str(stt), {})[str(k)] = int(n)
        out["counts_before"] = counts_now

        # 1) Steam sync ---------------------------------------------------------------
        if "steam" not in skip and left(60):
            try:
                payload = steam_sync.sync_once(db, do_match=True, match_limit=int(ARGS.get("match_limit") or 10))
                out["phases"]["steam_sync"] = {"counts": payload.get("counts") or {}, "errors": payload.get("errors") or []}
            except Exception as e:
                db.rollback()
                out["phases"]["steam_sync"] = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
                out["errors"].append("steam_sync: " + type(e).__name__)

        # 2) AppID fix ----------------------------------------------------------------
        if "appid" not in skip:
            fixed, missing = [], []
            try:
                rows = db.query(M.DownloadListing).filter(M.DownloadListing.status.in_(("approved", "pending"))).all()
                for r in rows:
                    if r.steam_appid:
                        continue
                    appid = appid_from_url(r.source_site_url)
                    if not appid:
                        for p in (r.download_parts or []):
                            appid = appid_from_url((p or {}).get("url"))
                            if appid:
                                break
                    if not appid:
                        try:
                            m = steam_import.match_title(r.title) or {}
                            if m.get("appid"):
                                lk = steam_import.lookup(int(m["appid"])) or {}
                                if lk.get("ok"):
                                    try:
                                        sc = float(steam_crawl.title_score(lk.get("name") or "", r.title))
                                    except Exception:
                                        sc = float(m.get("score") or 0)
                                    if sc >= 0.82:
                                        appid = int(m["appid"])
                        except Exception:
                            appid = 0
                    if appid:
                        fixed.append((r.id, r.title[:50], int(appid)))
                        if not DRY:
                            r.steam_appid = int(appid)
                    else:
                        missing.append((r.id, r.title[:60]))
                if fixed and not DRY:
                    db.commit()
            except Exception as e:
                db.rollback()
                out["errors"].append("appid: " + type(e).__name__)
                fixed, missing = [], []
            out["phases"]["appid_fix"] = {"fixed": len(fixed), "missing": len(missing), "fixed_sample": fixed[:10], "missing_sample": missing[:10]}

        # 3) Steam art -> ritro-images -------------------------------------------------
        if "art" not in skip and left(60):
            art_info = {"token": bool(github_images.token()), "checked": 0, "missing": [], "uploaded": [], "failed": []}
            try:
                base = github_images.base_url()
                seen_ids = set()
                rows = [r for r in db.query(M.DownloadListing).filter(M.DownloadListing.status.in_(("approved", "pending"))).order_by(M.DownloadListing.status.desc(), M.DownloadListing.id).all() if r.steam_appid]
                limit = int(ARGS.get("art_limit") or 12)
                for r in rows:
                    appid = int(r.steam_appid)
                    if appid in seen_ids:
                        continue
                    seen_ids.add(appid)
                    art_info["checked"] += 1
                    rel_cover = f"covers/steam/{appid}.webp"
                    if github_images.exists(rel_cover):
                        # make sure listing points at jsDelivr cover
                        want = f"{base}/{rel_cover}"
                        imgs = list(r.images or [])
                        if not imgs or github_images.is_steam_url(str(imgs[0])) or (str(imgs[0]).startswith("http") and "ritro-images" not in str(imgs[0]) and "raw.githubusercontent" not in str(imgs[0])):
                            if not DRY and imgs != [want] + imgs[1:]:
                                r.images = [want] + [x for x in imgs[1:] if x != want]
                                db.commit()
                        continue
                    art_info["missing"].append(appid)
                    if len(art_info["uploaded"]) + len(art_info["failed"]) >= limit or not left(45):
                        continue
                    if not art_info["token"]:
                        continue
                    try:
                        lk = steam_import.lookup(appid) or {}
                        urls = steam_art_urls(appid, lk)
                        cover_raw = None
                        for cu in urls["covers"]:
                            data, ct, _ = http_get(cu, timeout=15)
                            if data and (ct or "").lower().startswith("image/"):
                                cover_raw = data
                                break
                        if not cover_raw:
                            art_info["failed"].append({"appid": appid, "why": "no_cover_src"})
                            continue
                        webp = to_webp_bytes(cover_raw)
                        if not webp:
                            art_info["failed"].append({"appid": appid, "why": "webp_fail"})
                            continue
                        if not DRY:
                            ok1 = github_images.upload_bytes(rel_cover, webp, message=f"weekly: steam cover {appid}")
                            # hero + logo
                            for rel, key in ((f"heroes/steam/{appid}.webp", "hero"), (f"logos/steam/{appid}.webp", "logo")):
                                if github_images.exists(rel):
                                    continue
                                raw2, ct2, _ = http_get(urls[key], timeout=15)
                                if raw2 and (ct2 or "").lower().startswith("image/"):
                                    w2 = to_webp_bytes(raw2, max_w=1280 if key == "hero" else 0)
                                    if w2:
                                        github_images.upload_bytes(rel, w2, message=f"weekly: steam {key} {appid}")
                            # screenshots (up to 4) if shots enabled
                            if ARGS.get("screenshots", True):
                                for idx, su in enumerate(urls["shots"][:4], 1):
                                    rel_s = f"gallery/steam/{appid}-{idx}.webp"
                                    if github_images.exists(rel_s):
                                        continue
                                    raw3, ct3, _ = http_get(su, timeout=15)
                                    if raw3 and (ct3 or "").lower().startswith("image/"):
                                        w3 = to_webp_bytes(raw3, max_w=1280)
                                        if w3:
                                            github_images.upload_bytes(rel_s, w3, message=f"weekly: steam shot {appid}-{idx}")
                            if ok1:
                                art_info["uploaded"].append(appid)
                                want = f"{base}/{rel_cover}"
                                if not list(r.images or []) or github_images.is_steam_url(str((r.images or [""])[0])):
                                    r.images = [want] + [x for x in (r.images or [])[1:] if x != want][:5]
                                    db.commit()
                            else:
                                art_info["failed"].append({"appid": appid, "why": "upload_fail"})
                        else:
                            art_info["uploaded"].append(appid)
                    except Exception as e:
                        art_info["failed"].append({"appid": appid, "why": type(e).__name__})
                art_info["missing"] = art_info["missing"][:40]
            except Exception as e:
                out["errors"].append("art: " + type(e).__name__)
            out["phases"]["art"] = art_info

        # 4) Download link health -------------------------------------------------------
        if "health" not in skip and left(60):
            health = {"checked_listings": 0, "checked_links": 0, "healthy": 0, "dead": [], "unpublished": [], "errors": 0}
            try:
                rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").order_by(M.DownloadListing.id).all()
                health["checked_listings"] = len(rows)

                def check_row(r):
                    urls = list(dict.fromkeys(parts_of(r, eds_map)))
                    bad = 0
                    for u in urls:
                        ok, _ = probe_live(u)
                        if ok:
                            return r.id, True, len(urls), urls
                        bad += 1
                    return r.id, False, len(urls), urls

                with cf.ThreadPoolExecutor(max_workers=8) as ex:
                    results = list(ex.map(check_row, rows))
                by_id = {r.id: r for r in rows}
                for rid, ok, n, urls in results:
                    health["checked_links"] += n
                    r = by_id.get(rid)
                    if ok:
                        health["healthy"] += 1
                        continue
                    health["dead"].append({"id": rid, "title": (r.title or "")[:60] if r else "", "parts": n})
                    if r is not None and not DRY:
                        r.status = "unpublished"
                        r.moderation_note = "لینک دانلود در دسترس نیست (بررسی خودکار هفتگی)"
                        health["unpublished"].append(rid)
                if not DRY:
                    db.commit()
            except Exception as e:
                db.rollback()
                out["errors"].append("health: " + type(e).__name__)
                health["error"] = str(e)[:160]
            out["phases"]["health"] = health

        # 5) Source-site crawl (crawlsrc) ------------------------------------------------
        if "sources" not in skip and left(120):
            try:
                mod = load_crawlsrc()
                if mod is None:
                    out["phases"]["sources"] = {"error": "crawlsrc.py not found"}
                else:
                    mod.DRY = DRY
                    mod.ARGS = {"mode": "run", "dry_run": DRY, "publish": True, "max_per_source": int(ARGS.get("max_per_source") or 4),
                                "budget": max(60, int(DEADLINE - time.time() - 90))}
                    mod.DEADLINE = time.time() + mod.ARGS["budget"]
                    mod.T0 = time.time()
                    try:
                        res = mod.run()
                    except SystemExit:
                        res = {"error": "exit"}
                    out["phases"]["sources"] = {
                        "created": len(res.get("created") or []), "would_create": len(res.get("would_create") or []),
                        "updated": res.get("updated") or [], "errors": res.get("errors") or [],
                        "sources": {k: {"disc": v.get("discovered", 0), "created": v.get("created", 0),
                                        "would": v.get("would_create", 0), "skipped": v.get("skipped") or {},
                                        "errors": v.get("errors") or []} for k, v in (res.get("sources") or {}).items()},
                        "created_sample": [c.get("title") for c in (res.get("created") or res.get("would_create") or [])][:15],
                    }
            except Exception as e:
                db.rollback()
                out["errors"].append("sources: " + type(e).__name__)
                out["phases"]["sources"] = {"error": f"{type(e).__name__}: {str(e)[:160]}"}

        # 6) New games from Steam popular ------------------------------------------------
        if "games" not in skip and left(90):
            ginfo = {"appids": 0, "tried": 0, "no_match": 0, "no_live_download": 0, "created": [], "would_create": [], "failed": 0}
            try:
                lists = steam_sync.latest_lists(db)
                appids = steam_crawl.steam_popular_appids(lists)
                ginfo["appids"] = len(appids)
                have = set()
                for (appid,) in db.query(M.DownloadListing.steam_appid).all():
                    try:
                        if appid:
                            have.add(int(appid))
                    except Exception:
                        pass
                existing_urls = set()
                for (u,) in db.query(M.DownloadListing.source_site_url).all():
                    if u:
                        existing_urls.add(steam_crawl.normalize_site_url(u))
                max_new = int(ARGS.get("max_new_games") or 6)
                delay = 1.0
                for appid in appids:
                    if len(ginfo["created"]) + len(ginfo["would_create"]) >= max_new or not left(60):
                        break
                    if appid in have:
                        continue
                    ginfo["tried"] += 1
                    try:
                        lk = steam_import.lookup(int(appid)) or {}
                        if not lk.get("ok"):
                            ginfo["failed"] += 1
                            continue
                        title = (lk.get("name") or "").strip()
                        search = steam_crawl.search_iranian_sites(title)
                        match = search.get("match")
                        if not match or not match.get("url"):
                            ginfo["no_match"] += 1
                            time.sleep(delay)
                            continue
                        post_url = match["url"]
                        page = {}
                        try:
                            page = steam_crawl.page_info(post_url, str(match.get("site_key") or "")) if hasattr(steam_crawl, "page_info") else {}
                        except Exception:
                            page = {}
                        if not page:
                            page = page_info_local(post_url, str(match.get("site_key") or ""), steam_crawl, link_import, link_check)
                        parts = [p for p in (page.get("download_parts") or []) if str((p or {}).get("url") or "").strip()]
                        if not parts:
                            ginfo["no_live_download"] += 1
                            time.sleep(delay)
                            continue
                        if steam_crawl.normalize_site_url(post_url) in existing_urls:
                            continue
                        desc = (page.get("description") or lk.get("summary") or lk.get("description") or "").strip()
                        if len(desc) < 40:
                            desc = f"{title} — دانلود از {match.get('site_name')}."
                        summary = (desc[:240]).strip()
                        body = (page.get("body") or desc)[:19000]
                        cover = ""
                        try:
                            if github_images.exists(f"covers/steam/{appid}.webp"):
                                cover = f"{github_images.base_url()}/covers/steam/{appid}.webp"
                            else:
                                urls = steam_art_urls(appid, lk)
                                cover = urls["covers"][0]
                        except Exception:
                            cover = ""
                        shots = [str(s) for s in (lk.get("screenshots") or []) if str(s).startswith("http")][:5]
                        images = ([cover] if cover else []) + [s for s in shots if s != cover][:5]
                        tag_names = []
                        try:
                            tag_names = steam_import.genre_tag_names(lk.get("genres") or [])[:8]
                        except Exception:
                            tag_names = []
                        if not tag_names:
                            tag_names = ["بازی"]
                        groups = [g for g in (page.get("download_groups") or []) if isinstance(g, dict)]
                        url_group = {}
                        for g in groups:
                            gname = str(g.get("crack") or g.get("label") or g.get("version") or "").strip()[:40]
                            for gu in (g.get("urls") or []):
                                if gname:
                                    url_group[str(gu)] = gname
                        clean_parts = []
                        for i, p in enumerate(parts[:6], 1):
                            lab = str(p.get("label") or "دانلود").strip()[:58]
                            if len(parts) > 1:
                                lab = f"{lab} ({i})"[:60]
                            item = {"label": lab, "url": str(p["url"])}
                            gname = url_group.get(str(p["url"])) or str(p.get("crack") or p.get("group") or "").strip()[:40]
                            if gname:
                                item["crack"] = gname
                            clean_parts.append(item)
                        comp_entries = []
                        try:
                            det = steam_import.fetch_app_details(int(appid)) or {}
                            from app.services import companies as _companies
                            comp_entries = _companies.steam_company_entries(
                                {"developers": det.get("developers") or [], "publishers": det.get("publishers") or []}, limit=3)
                        except Exception:
                            comp_entries = []
                        comp_payload = [{"name": e.get("name"), "logo": e.get("logo") or "", "url": e.get("url") or ""}
                                        for e in comp_entries if e.get("name")]
                        raw = {
                            "title": title[:120], "kind": "game", "summary": summary, "description": desc[:600],
                            "body": body, "source_site_name": str(match.get("site_name") or "منبع")[:120],
                            "source_site_url": post_url, "source_site_logo": "", "images": images,
                            "gallery_media": [], "requirements_min": str(page.get("requirements_min") or lk.get("requirements_min") or "")[:2000],
                            "requirements_recommended": str(page.get("requirements_recommended") or lk.get("requirements_recommended") or "")[:2000],
                            "companies": comp_payload, "download_parts": clean_parts,
                            "archive_password": str(page.get("archive_password") or "")[:120],
                            "tags": tag_names, "contributor_name": "Pally", "file_size_label": str((page.get("metadata") or {}).get("file_size") or "")[:40],
                            "file_format": "", "version": str(page.get("version") or "")[:40], "video_url": "",
                        }
                        if DRY:
                            ginfo["would_create"].append({"appid": appid, "title": title[:70], "site": match.get("site_name"), "parts": len(clean_parts), "score": match.get("score")})
                        else:
                            clean = dl_svc.validate_listing_payload(raw, require_parts=True)
                            clean["steam_appid"] = int(appid)
                            src_row = resolve_or_create_source(db, str(match.get("site_name") or "منبع"), str(match.get("site_base") or post_url))
                            draft = dl_api._create_listing(db, None, actor, clean, status="pending", sources=[src_row])
                            try:
                                if comp_entries and draft is not None and not getattr(draft, "company_id", None):
                                    from app.services import companies as _companies
                                    crow = _companies.ensure_steam_companies(db, entries=comp_entries)
                                    if crow:
                                        draft.company_id = crow[0].id
                                        db.flush()
                            except Exception:
                                pass
                            ginfo["created"].append({"id": draft.id, "appid": appid, "title": draft.title[:70], "site": match.get("site_name"), "parts": len(clean_parts)})
                            have.add(int(appid))
                            existing_urls.add(steam_crawl.normalize_site_url(post_url))
                        time.sleep(delay)
                    except Exception as e:
                        db.rollback()
                        ginfo["failed"] += 1
                        out["errors"].append(f"game {appid}: {type(e).__name__}")
            except Exception as e:
                db.rollback()
                out["errors"].append("games: " + type(e).__name__)
                ginfo["error"] = str(e)[:160]
            out["phases"]["games"] = ginfo

        # 7) Tags ------------------------------------------------------------------------
        if "tags" not in skip:
            tinfo = {"merged_listings": 0, "removed": 0, "before": 0, "after": 0}
            try:
                tinfo["before"] = int(db.query(func.count(M.Tag.id)).scalar() or 0)
                fn = getattr(tags_svc, "merge_bilingual_listings", None)
                if fn:
                    m = fn(db, dry_run=DRY)
                    tinfo["merged_listings"] = int(m.get("listings_changed") or 0) if isinstance(m, dict) else int(m or 0)
                if not DRY:
                    tinfo["removed"] = int(tags_svc.purge_unused_tags(db, grace_hours=0.0) or 0)
                    db.commit()
                tinfo["after"] = int(db.query(func.count(M.Tag.id)).scalar() or 0)
            except Exception as e:
                db.rollback()
                out["errors"].append("tags: " + type(e).__name__)
                tinfo["error"] = str(e)[:160]
            out["phases"]["tags"] = tinfo

        counts_after = {}
        for stt, k, n in db.query(M.DownloadListing.status, M.DownloadListing.kind, func.count(M.DownloadListing.id)).group_by(M.DownloadListing.status, M.DownloadListing.kind).all():
            counts_after.setdefault(str(stt), {})[str(k)] = int(n)
        out["counts_after"] = counts_after
        if not DRY:
            try:
                row = db.get(M.AppSetting, "weekly_crawler_last")
                val = json.dumps(out, ensure_ascii=False, default=str)
                if row is None:
                    db.add(M.AppSetting(key="weekly_crawler_last", value=val))
                else:
                    row.value = val
                db.commit()
            except Exception:
                db.rollback()
    except Exception as e:
        out["errors"].append(f"main: {type(e).__name__}: {str(e)[:200]}")
    finally:
        try:
            db.close()
        except Exception:
            pass
    out["elapsed"] = int(time.time() - T0)
    return out


def page_info_local(url, site_key, steam_crawl, link_import, link_check):
    """Generic matched-page adapter: description + live-checked download links."""
    try:
        raw, ct, final = link_import.fetch_page(url)
    except Exception:
        return {}
    if not raw:
        return {}
    post = {}
    try:
        if link_import.is_par30_page(url):
            post = link_import.read_par30_post(raw, ct, final or url)
    except Exception:
        post = {}
    if not post:
        parsed = link_import.parse_html(raw, ct, final or url)
        post = {"description": parsed.get("description") or parsed.get("summary") or "",
                "body": parsed.get("body") or parsed.get("description") or "",
                "title": parsed.get("title") or ""}
        anchors = parsed.get("anchors") or []
    else:
        anchors = []
    # candidate links: page's own anchors + regex anchors
    text = link_import.decode_html(raw, ct)
    cands = []
    for a in anchors:
        href = a.get("href") if isinstance(a, dict) else (a[0] if isinstance(a, (list, tuple)) and a else "")
        label = a.get("text") if isinstance(a, dict) else (a[1] if isinstance(a, (list, tuple)) and len(a) > 1 else "")
        if href:
            cands.append((urllib.parse.urljoin(final or url, str(href)), str(label or "")))
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', text or "", re.I | re.S):
        href = re.sub(r"<[^>]+>", " ", m.group(2))
        cands.append((urllib.parse.urljoin(final or url, m.group(1)), " ".join(href.split())[:80]))
    scored, seen = [], set()
    host0 = (urllib.parse.urlsplit(final or url).hostname or "").lower().replace("www.", "")
    for full, label in cands:
        low = full.lower()
        if not low.startswith(("http://", "https://")) or low.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".css", ".js", ".svg", ".mp4")):
            continue
        if any(x in low for x in ("wp-login", "add-to-cart", "wp-json", "/feed", "instagram.com", "facebook.com", "twitter.com", "t.me/share", "youtube.com", "aparat.com", "google.com")):
            continue
        if steam_crawl.normalize_site_url(full) == steam_crawl.normalize_site_url(final or url):
            continue
        h = (urllib.parse.urlsplit(full).hostname or "").lower()
        score = 0
        if any(d in h for d in ("drive.google", "mediafire", "mega.nz", "dropbox", "dl.", "download", "cdn", "s3.", "storage", "upload", "file", "pgupgame", "dlget", "dlhas", "mehrfile", "archive.org", "daramet", "pirategames", "farsroid", "soft98")):
            score += 5
        if any(low.split("?")[0].endswith(e) for e in (".zip", ".rar", ".7z", ".apk", ".iso", ".part", ".bin")):
            score += 4
        if re.search(r"(دانلود|Download|\bDL\b|پارت|قسمت|Direct)", label or "", re.I):
            score += 3
        if re.search(r"(/download|/dl/|/dl\.|\?dl=|/get/|/file/|/go/|/redirect|/f/|/downloads/)", (urllib.parse.urlsplit(full).path or "").lower()):
            score += 3
        if h == host0 and score < 3:
            score = 0
        if score <= 0:
            continue
        key = steam_crawl.normalize_site_url(full)
        if key in seen:
            continue
        seen.add(key)
        scored.append((score, full, label))
    scored.sort(key=lambda x: -x[0])
    parts = []
    for score, full, label in scored[:12]:
        ok, _ = probe_live(full)
        if not ok:
            continue
        lab = (label or "دانلود مستقیم")[:54]
        parts.append({"label": lab, "url": full})
        if len(parts) >= 5:
            break
    post["download_parts"] = parts
    return post


def main():
    out = run()
    print("WEEKLY_JSON:" + json.dumps(out, ensure_ascii=False, default=str), flush=True)
    sys.stdout.flush()


if __name__ == "__main__":
    main()
