"""Audit every approved game listing for an empty or non-working download section.

Reads the live DB (API container), the public listing API (what the page loads),
the live public page HTML and probes every download part URL.
Prints a compact JSON report (and B64ZIP of the same) for reading in the run log.
"""
import sys, os, json, base64, zlib, re, ssl, socket, time, datetime
import urllib.request, urllib.error, urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, "/app")
socket.setdefaulttimeout(15)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
KINDMAP = {"game": "Game", "mod": "Mod", "localization": "Localization", "tool": "Tool", "featured": "Featured"}


def arg():
    raw = os.environ.get("OPS_ARG_B64") or ""
    if not raw:
        return {}
    try:
        return json.loads(base64.b64decode(raw).decode())
    except Exception:
        return {}


def b64out(obj):
    s = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(s, 9)).decode("ascii"))


def probe(url, timeout=14):
    r = {"url": url, "status": 0, "err": "", "final": "", "ct": "", "clen": ""}
    if not url:
        r["err"] = "empty-url"
        return r
    if not re.match(r"^https?://", url, re.I):
        r["err"] = "not-http"
        return r
    last = ""
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-2047"})):
        try:
            req = urllib.request.Request(url, method=method, headers={
                "User-Agent": UA, "Accept": "*/*", "Accept-Language": "fa,en;q=0.8", **extra})
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
                r["status"] = int(getattr(resp, "status", 200) or 200)
                r["final"] = resp.geturl() or url
                r["ct"] = (resp.headers.get("Content-Type") or "")[:80]
                r["clen"] = (resp.headers.get("Content-Length") or "")[:20]
                if method != "HEAD":
                    try:
                        resp.read(2048)
                    except Exception:
                        pass
                r["err"] = ""
                return r
        except urllib.error.HTTPError as e:
            r["status"] = int(e.code or 0)
            r["final"] = getattr(e, "url", "") or url
            r["ct"] = ((e.headers.get("Content-Type") if getattr(e, "headers", None) else "") or "")[:80]
            last = "HTTP %s" % e.code
            if method == "HEAD" and e.code in (400, 403, 405, 501):
                continue
            break
        except Exception as e:
            last = type(e).__name__ + ": " + str(e)[:140]
            continue
    r["err"] = last
    return r


def norm_part(p, gate):
    if not isinstance(p, dict):
        return {"label": "", "url": "", "hosted": False, "raw": str(p)[:200]}
    url = str(p.get("url") or "").strip()
    host_flag = bool(p.get("hosted"))
    is_hosted = bool(gate and url and gate.is_hosted(url)) or host_flag or url.startswith("/data/downloads/")
    return {"label": str(p.get("label") or ""), "url": url, "hosted": is_hosted,
            "hosted_flag": host_flag}


def page_parts(d):
    """Mirror ListingPage.svelte's `parts` derived value: what the page draws without a click."""
    eds = d["editions"]
    own = d["download_parts"]
    if not eds:
        return own
    default = next((e for e in eds if e.get("is_default") and e.get("kind") == "edition"), None) \
        or next((e for e in eds if e.get("kind") == "edition"), None) or eds[0]
    active = default
    if active and active["parts"]:
        return active["parts"]
    if own:
        return own
    first = next((e["parts"] for e in eds if e["parts"]), None)
    return first or []


def main():
    a = arg()
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func, text
    try:
        from app.services import download_gate as gate
    except Exception:
        gate = None

    res = {"at": datetime.datetime.utcnow().isoformat() + "Z"}
    db = SessionLocal()
    listings = []
    try:
        res["counts"] = {}
        for st, kind, n in db.query(M.DownloadListing.status, M.DownloadListing.kind,
                                    func.count(M.DownloadListing.id)).group_by(
                M.DownloadListing.status, M.DownloadListing.kind).all():
            res["counts"].setdefault(str(st), {})[str(kind)] = int(n)
        res["total_listings"] = int(db.query(func.count(M.DownloadListing.id)).scalar() or 0)

        src_by = defaultdict(list)
        try:
            for ls, ss in db.query(M.ListingSource, M.SourceSite).join(
                    M.SourceSite, M.ListingSource.source_id == M.SourceSite.id).order_by(
                    M.ListingSource.listing_id, M.ListingSource.sort_order).all():
                src_by[ls.listing_id].append({"name": getattr(ss, "name", ""),
                                              "url": getattr(ss, "url", ""),
                                              "kind": getattr(ss, "kind", "")})
        except Exception as e:
            res["listing_sources_err"] = repr(e)[:200]

        eds_by = defaultdict(list)
        for e in db.query(M.ListingEdition).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all():
            eds_by[e.listing_id].append({
                "id": e.id, "kind": e.kind, "platform": e.platform,
                "title": e.title or "", "version": e.version or "",
                "size_label": e.size_label or "", "file_format": e.file_format or "",
                "is_default": bool(e.is_default), "sort_order": e.sort_order,
                "archive_password": e.archive_password or "",
                "parts": [norm_part(p, gate) for p in (e.download_parts or [])],
                "raw_parts": e.download_parts or [],
            })

        cols = [c.name for c in M.DownloadListing.__table__.columns]
        has_price = "price_toman" in cols
        for r in db.query(M.DownloadListing).order_by(M.DownloadListing.id).all():
            d = {
                "id": r.id, "slug": r.slug, "title": r.title, "kind": r.kind, "status": r.status,
                "source_site_name": r.source_site_name or "",
                "source_site_url": r.source_site_url or "",
                "sources": src_by.get(r.id, []),
                "steam_appid": r.steam_appid,
                "game_listing_id": r.game_listing_id,
                "version": r.version or "", "file_size_label": r.file_size_label or "",
                "file_format": r.file_format or "",
                "price_toman": getattr(r, "price_toman", None) if has_price else None,
                "archive_password": r.archive_password or "",
                "created_at": str(r.created_at), "published_at": str(r.published_at),
                "view_count": r.view_count, "download_count": r.download_count,
                "download_parts": [norm_part(p, gate) for p in (r.download_parts or [])],
                "raw_download_parts": r.download_parts or [],
                "editions": eds_by.get(r.id, []),
                "moderation_note": (r.moderation_note or "")[:200],
            }
            d["path"] = "/" + urllib.parse.quote(d["slug"], safe="-") + "/" + \
                        KINDMAP.get(d["kind"], d["kind"].title()) + "/" + str(d["id"])
            d["all_parts"] = d["download_parts"] + [p for e in d["editions"] for p in e["parts"]]
            d["parts_total"] = len(d["all_parts"])
            d["editions_total"] = len(d["editions"])
            d["page_parts_n"] = len(page_parts(d))
            listings.append(d)
    finally:
        db.close()

    try:
        with urllib.request.urlopen("http://127.0.0.1:8010/api/maintenance/status", timeout=10, context=CTX) as r:
            res["maintenance"] = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        res["maintenance_error"] = type(e).__name__ + ": " + str(e)[:120]

    approved = [d for d in listings if d["status"] == "approved"]
    approved_games = [d for d in approved if d["kind"] == "game"]

    urls = set()
    for d in approved_games:
        for p in d["all_parts"]:
            if p["url"] and not p["hosted"]:
                urls.add(p["url"])
    probe_map = {}
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(probe, u): u for u in sorted(urls)}
        for f in as_completed(futs):
            u = futs[f]
            try:
                probe_map[u] = f.result()
            except Exception as e:
                probe_map[u] = {"url": u, "status": 0, "err": type(e).__name__ + ": " + str(e)[:120]}

    def part_check(p):
        out = dict(p)
        if p["hosted"]:
            key = gate.hosted_key(p["url"]) if gate else None
            try:
                ready = bool(gate and key and gate.is_ready(key))
            except Exception:
                ready = False
            out["working"] = ready
            out["kind"] = "hosted-ok" if ready else "hosted-missing"
            out["key"] = key or ""
            return out
        pr = probe_map.get(p["url"], {"status": 0, "err": "not-probed", "ct": "", "final": ""})
        out["probe"] = pr
        st = int(pr.get("status") or 0)
        ct = (pr.get("ct") or "").lower()
        ok = 200 <= st < 400
        out["working"] = ok
        if not p["url"]:
            out["kind"] = "empty-url"
        elif not ok:
            out["kind"] = "dead"
        elif ct.startswith("text/html"):
            out["kind"] = "html-page"
        else:
            out["kind"] = "ok"
        return out

    for d in approved_games:
        d["checked_listing_parts"] = [part_check(p) for p in d["download_parts"]]
        for e in d["editions"]:
            e["checked_parts"] = [part_check(p) for p in e["parts"]]
        d["checked_all_parts"] = d["checked_listing_parts"] + [p for e in d["editions"] for p in e["checked_parts"]]
        d["working_count"] = sum(1 for p in d["checked_all_parts"] if p.get("working"))
        d["dead_count"] = sum(1 for p in d["checked_all_parts"] if not p.get("working"))
        d["html_count"] = sum(1 for p in d["checked_all_parts"] if p.get("kind") == "html-page")
        d["editions_without_parts"] = [e["id"] for e in d["editions"] if not e["parts"]]
        pp = page_parts(d)
        pp_checked = []
        for p in pp:
            for cp in d["checked_all_parts"]:
                if cp["url"] == p["url"] and cp["label"] == p["label"]:
                    pp_checked.append(cp)
                    break
        d["page_parts_working"] = sum(1 for p in pp_checked if p.get("working"))
        d["page_parts_checked"] = pp_checked

        reasons = []
        if d["parts_total"] == 0:
            reasons.append("no-parts")
        elif d["working_count"] == 0:
            reasons.append("no-working-part")
        if d["editions_total"] and d["editions_without_parts"] and d["working_count"] and d["kind"] == "game":
            missing_names = [e for e in d["editions"] if not e["parts"] and not (e.get("is_default") and d["download_parts"])]
            if missing_names:
                reasons.append("empty-edition")
        if d["parts_total"] and d["working_count"] == 0:
            kinds = Counter(p.get("kind") for p in d["checked_all_parts"])
            if kinds.get("html-page"):
                reasons.append("only-html-pages")
        d["reasons"] = reasons

    def check_api(d):
        try:
            url = "http://127.0.0.1:8010/api/listings/%d" % d["id"]
            with urllib.request.urlopen(url, timeout=15, context=CTX) as r:
                payload = json.loads(r.read().decode("utf-8"))
            api_parts = payload.get("download_parts") or []
            api_eds = payload.get("editions") or []
            return {
                "status": 200,
                "parts_n": len(api_parts),
                "editions_n": len(api_eds),
                "editions_with_parts": sum(1 for e in api_eds if (e.get("download_parts") or [])),
                "first_part_url": (payload.get("first_part_url") or "")[:160],
                "first_part_hosted": bool(payload.get("first_part_hosted")),
                "parts_count": payload.get("parts_count"),
                "title": payload.get("title"),
                "status_field": payload.get("status"),
            }
        except Exception as e:
            return {"status": getattr(e, "code", 0), "error": type(e).__name__ + ": " + str(e)[:160]}

    def check_page(d):
        try:
            url = "https://ritrohub.ir" + d["path"]
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20, context=CTX) as r:
                html = r.read(400000).decode("utf-8", "replace")
                st = int(getattr(r, "status", 200) or 200)
            return {
                "status": st,
                "len": len(html),
                "no_link_text": "\u0644\u06cc\u0646\u06a9 \u062f\u0627\u0646\u0644\u0648\u062f \u062b\u0628\u062a \u0646\u0634\u062f\u0647" in html,
                "no_edition_parts_text": "\u067e\u0627\u0631\u062a\u06cc \u062b\u0628\u062a \u0646\u0634\u062f\u0647" in html,
                "has_downloads_section": 'id="downloads"' in html or "DOWNLOADS" in html,
                "has_part_btn": "part-btn" in html,
                "search_phrase": "\u062f\u0627\u0646\u0644\u0648\u062f \u0628\u0627\u0632\u06cc" in html,
            }
        except Exception as e:
            return {"status": getattr(e, "code", 0), "error": type(e).__name__ + ": " + str(e)[:160]}

    with ThreadPoolExecutor(max_workers=6) as ex:
        api_f = {ex.submit(check_api, d): d["id"] for d in approved_games}
        page_f = {ex.submit(check_page, d): d["id"] for d in approved_games}
        api_map, page_map = {}, {}
        for f in as_completed(api_f):
            api_map[api_f[f]] = f.result()
        for f in as_completed(page_f):
            page_map[page_f[f]] = f.result()
    for d in approved_games:
        d["api"] = api_map.get(d["id"], {})
        d["live_page"] = page_map.get(d["id"], {})
        if d["live_page"].get("no_link_text"):
            d["reasons"].append("page-says-no-link")

    other_approved = [d for d in approved if d["kind"] != "game"]
    for d in other_approved:
        d["checked_listing_parts"] = [part_check(p) for p in d["download_parts"]]
        for e in d["editions"]:
            e["checked_parts"] = [part_check(p) for p in e["parts"]]
        d["checked_all_parts"] = d["checked_listing_parts"] + [p for e in d["editions"] for p in e["checked_parts"]]
        d["working_count"] = sum(1 for p in d["checked_all_parts"] if p.get("working"))
        d["parts_total"] = len(d["checked_all_parts"])
        reasons = []
        if d["parts_total"] == 0:
            reasons.append("no-parts")
        elif d["working_count"] == 0:
            reasons.append("no-working-part")
        d["reasons"] = reasons

    drafts = []
    for d in listings:
        if d["kind"] != "game" or d["status"] == "approved":
            continue
        drafts.append({
            "id": d["id"], "title": d["title"], "status": d["status"],
            "source_site_name": d["source_site_name"], "source_site_url": d["source_site_url"],
            "sources": d["sources"], "steam_appid": d["steam_appid"],
            "game_listing_id": d["game_listing_id"],
            "download_parts": d["download_parts"],
            "editions": [{"id": e["id"], "title": e["title"], "kind": e["kind"],
                          "platform": e["platform"], "is_default": e["is_default"], "parts": e["parts"]}
                         for e in d["editions"]],
            "parts_total": d["parts_total"],
            "created_at": d["created_at"], "moderation_note": d["moderation_note"],
        })

    broken = [d for d in approved_games if d["reasons"]]
    res["approved_games_total"] = len(approved_games)
    res["broken_count"] = len(broken)
    res["broken"] = broken
    res["broken_ids"] = [d["id"] for d in broken]
    res["approved_games_summary"] = [{
        "id": d["id"], "title": d["title"], "slug": d["slug"], "path": d["path"],
        "sources": [s.get("name") for s in d["sources"]] or [d["source_site_name"]],
        "source_site_url": d["source_site_url"],
        "steam_appid": d["steam_appid"],
        "parts": d["parts_total"], "working": d["working_count"], "html": d["html_count"],
        "editions": d["editions_total"], "editions_without_parts": d["editions_without_parts"],
        "page_parts_n": d["page_parts_n"],
        "page_parts_working": d["page_parts_working"],
        "reasons": d["reasons"],
        "api": d["api"], "live_page": d["live_page"],
        "created_at": d["created_at"],
    } for d in approved_games]
    res["other_approved_broken"] = [{
        "id": d["id"], "title": d["title"], "kind": d["kind"], "parts": d["parts_total"],
        "working": d["working_count"], "reasons": d["reasons"], "source_site_url": d["source_site_url"],
    } for d in other_approved if d["reasons"]]
    res["other_approved_total"] = len(other_approved)
    res["draft_games"] = drafts
    res["probe_failures"] = [p for p in probe_map.values() if not (200 <= int(p.get("status") or 0) < 400)]
    res["probe_total"] = len(probe_map)
    res["probe_ok"] = len(probe_map) - len(res["probe_failures"])

    compact = {k: v for k, v in res.items() if k not in ("broken", "draft_games", "probe_failures")}
    print(json.dumps(compact, ensure_ascii=False, default=str))
    b64out(res)


if __name__ == "__main__":
    main()
