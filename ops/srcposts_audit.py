"""Audit source-post listings (channel posts) and group their download parts per crack/edition.

Run on the live API container by ops-run / ops-one (one JSON line in the run log).
ARG (plain or JSON in OPS_ARG_B64):
  "" or {}            -> read-only audit, prints SRCAUDIT {json}
  "apply"             -> split parts by crack/edition into separate ListingEdition rows
  "dump"              -> dump approved+pending listings + channel posts JSON (B64ZIP)
  {"mode":"audit"}    -> same as read-only
See docs/PALLY-COORDINATION.md 2026-12-23 for the request this answers.
"""
import sys, os, json, base64, zlib, re, datetime, unicodedata
sys.path.insert(0, "/app")

POST_RE = re.compile(r"https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/(\d+)", re.I)
CHAN_RE = re.compile(r"^https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/?$", re.I)
CRACK_RE = re.compile(
    r"\b(FitGirl|ElAmigos|DODI|RUNE|CODEX|Goldberg|OnlineFix|DARKSiDERS|PLAZA|TENOKE|SKIDROW|"
    r"EMPRESS|RELOADED|GOG|RAZOR1911|CPY|PROPHET|HOODLUM|TiNYiSO|SiMPLEX|DOGE|xatab|Canek77|"
    r"Masquerade|Chovka|KaOs|R\.?G\.? Mechanics|DARKSiDE|P2P|Steam\s*Backup)\b", re.I)
EDITION_RE = re.compile(
    r"(Deluxe|Ultimate|Gold\s*Edition|Complete|Definitive|Premium|Digital\s*Deluxe|Standard|"
    r"Enhanced|Remastered|GOTY|Game of the Year|Collection|Bundle|Edition|Repack|Portable|"
    r"نسخه\s*[^\s]+|کرک\s*[^\s]+)", re.I)
SIZE_TOKEN_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(KB|MB|GB|مگابایت|گیگابایت|مگ|گیگ)", re.I)
VERSION_TOKEN_RE = re.compile(r"\bv\d+(?:\.\d+)+[a-z]?\b|\bv\d+\b", re.I)
CANON = {
    "fitgirl": "FitGirl", "elamigos": "ElAmigos", "dodi": "DODI", "rune": "RUNE",
    "codex": "CODEX", "goldberg": "Goldberg", "onlinefix": "OnlineFix",
    "darksiders": "DARKSiDERS", "plaza": "PLAZA", "tenoke": "TENOKE", "skidrow": "SKIDROW",
    "empress": "EMPRESS", "reloaded": "RELOADED", "gog": "GOG", "razor1911": "RAZOR1911",
    "cpy": "CPY", "prophet": "PROPHET", "hoodlum": "HOODLUM", "tinyiso": "TiNYiSO",
    "simple": "SiMPLEX", "p2p": "P2P", "steam backup": "Steam Backup",
}
MAX_EDITIONS = 6


def arg():
    raw = os.environ.get("OPS_ARG_B64") or ""
    if not raw:
        return {}
    try:
        text = base64.b64decode(raw).decode("utf-8", "replace").strip()
    except Exception:
        return {}
    if not text:
        return {}
    low = text.lower()
    if low in ("apply", "dump", "audit"):
        return {"mode": low}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"arg_raw": text[:120]}


def fold(t):
    t = unicodedata.normalize("NFKC", str(t or ""))
    return t.replace("ي", "ی").replace("ك", "ک")


def clean_part(p, idx):
    if not isinstance(p, dict):
        return {"label": str(p)[:80], "url": "", "crack": "", "size": ""}
    return {
        "label": str(p.get("label") or "")[:80],
        "url": str(p.get("url") or "")[:400],
        "crack": str(p.get("crack") or p.get("edition") or p.get("group") or "")[:40],
        "size": str(p.get("size") or p.get("size_label") or "")[:24],
    }


def detect_group(part):
    """The crack/edition group a part belongs to, from its crack field, label or URL."""
    if part.get("crack"):
        return part["crack"][:40], "field"
    label = fold(part.get("label") or "")
    url = part.get("url") or ""
    for text in (label, url):
        m = CRACK_RE.search(text)
        if m:
            return " ".join(m.group(1).split())[:40], "crack-re"
    if label and not re.fullmatch(r"(دانلود|دانلود مستقیم|پارت\s*\d+|پست در کانال تلگرام|فایل در کانال تلگرام|لینک \d+)", label.strip(), re.I):
        m = EDITION_RE.search(label)
        if m:
            return " ".join(m.group(1).split())[:40], "edition-re"
    return "", ""


def group_parts(parts):
    """Group normalized parts by detected crack/edition name, keeping their order."""
    groups = []
    by_key = {}
    for i, p in enumerate(parts):
        name, how = detect_group(p)
        key = name.lower() if name else "__ungrouped__"
        g = by_key.get(key)
        if g is None:
            g = {"name": name or "", "how": how, "parts": [], "first_index": i}
            by_key[key] = g
            groups.append(g)
        g["parts"].append(p)
    return groups


def canonical_crack(name):
    k = " ".join(str(name or "").split()).lower()
    return CANON.get(k, " ".join(str(name or "").split()))


def parse_size_mb(text):
    m = SIZE_TOKEN_RE.search(str(text or ""))
    if not m:
        return 0.0
    try:
        n = float(m.group(1).replace(",", "."))
    except ValueError:
        return 0.0
    unit = m.group(2).lower()
    if unit.startswith("g") or unit.startswith("گیگ"):
        return n * 1024.0
    if unit == "kb":
        return n / 1024.0
    return n


def total_size_label(parts):
    sizes = []
    for p in parts:
        v = parse_size_mb(p.get("size") or "") or parse_size_mb(p.get("label") or "")
        if v:
            sizes.append(v)
    if sizes and len(sizes) == len(parts):
        total = sum(sizes)
        if total >= 1024:
            text = "%.1f GB" % (total / 1024.0)
            return text.replace(".0 GB", " GB")
        return "%d MB" % int(round(total))
    return ""


def platform_of(group):
    text = fold(group.get("name")) + " " + " ".join(fold(p.get("label")) for p in group.get("parts", [])[:3])
    if re.search(r"اندروید|android", text, re.I):
        return "android"
    if re.search(r"\bios\b|آی.?او.?اس|iphone|ipad", text, re.I):
        return "ios"
    if re.search(r"\b(ps[345]|playstation|xbox|switch|کنسول|console)\b", text, re.I):
        return "console"
    if re.search(r"لینوکس|linux", text, re.I):
        return "linux"
    return "pc"


def title_for_group(group, gname):
    if group.get("how") in ("crack-re", "field") or (gname and gname.lower() in CANON):
        return canonical_crack(gname or group.get("name"))[:120]
    lab = group.get("parts", [{}])[0].get("label") or ""
    t = fold(lab)
    t = re.sub(r"^[^:：]{1,40}[:：]\s*", "", t)
    t = re.sub(r"^(?:خرید|دانلود)\s+", "", t)
    t = re.sub(r"^فارسی\s*ساز\s*", "", t)
    t = t.strip(" ()[]«»")
    return (t or group.get("name") or "نسخه")[:120]


def version_for_group(group):
    for p in group.get("parts", [])[:3]:
        m = VERSION_TOKEN_RE.search(p.get("label") or "")
        if m:
            return m.group(0)
    return ""


def main():
    a = arg()
    mode = str(a.get("mode") or "audit").lower()
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    try:
        # ---- source registry: which rows are Telegram channels ----
        sources = db.query(M.SourceSite).all() if hasattr(M, "SourceSite") else []
        src_by_id = {s.id: s for s in sources}
        chan_handles = {}
        for s in sources:
            u = str(getattr(s, "url", "") or "").strip()
            m = CHAN_RE.match(u) or POST_RE.match(u)
            if m:
                chan_handles[m.group(1).lower()] = s

        links_by_listing = {}
        try:
            for ls in db.query(M.ListingSource).all():
                links_by_listing.setdefault(ls.listing_id, []).append(ls.source_id)
        except Exception:
            links_by_listing = {}

        editions_by_listing = {}
        try:
            for e in db.query(M.ListingEdition).order_by(M.ListingEdition.sort_order, M.ListingEdition.id).all():
                editions_by_listing.setdefault(e.listing_id, []).append(e)
        except Exception:
            editions_by_listing = {}

        rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()

        def post_info(row):
            parts = [clean_part(p, i) for i, p in enumerate(row.download_parts or [])]
            post_url = ""
            for p in parts:
                if POST_RE.match(p["url"]):
                    post_url = p["url"]
                    break
            if not post_url:
                m = POST_RE.match(str(row.source_site_url or ""))
                if m:
                    post_url = m.group(0)
            if not post_url:
                for sid in links_by_listing.get(row.id, []):
                    s = src_by_id.get(sid)
                    if s is not None:
                        m = POST_RE.match(str(getattr(s, "url", "") or ""))
                        if m:
                            post_url = m.group(0)
                            break
            handle = ""
            if post_url:
                m = POST_RE.match(post_url)
                handle = m.group(1) if m else ""
            if not handle:
                for sid in links_by_listing.get(row.id, []):
                    s = src_by_id.get(sid)
                    if s is not None:
                        m = CHAN_RE.match(str(getattr(s, "url", "") or "").strip()) or POST_RE.match(str(getattr(s, "url", "") or "").strip())
                        if m:
                            handle = m.group(1)
                            break
            if not handle and getattr(row, "source_id", None) in src_by_id:
                s = src_by_id[row.source_id]
                m = CHAN_RE.match(str(getattr(s, "url", "") or "").strip()) or POST_RE.match(str(getattr(s, "url", "") or "").strip())
                if m:
                    handle = m.group(1)
            linked_src = [src_by_id[sid] for sid in links_by_listing.get(row.id, []) if sid in src_by_id]
            is_tg = bool(post_url) or bool(handle and handle.lower() in chan_handles) or \
                any("t.me" in str(getattr(s, "url", "") or "").lower() for s in linked_src) or \
                ("t.me" in str(row.source_site_url or "").lower())
            return {"post_url": post_url, "handle": handle, "is_tg": is_tg, "parts": parts}

        counts = {}
        for r in rows:
            k = "%s/%s" % (r.status, r.kind)
            counts[k] = counts.get(k, 0) + 1

        audit_items = []
        need_split = []
        pending_post = []
        approved_post = []
        all_split = []
        all_multi = []
        games_info = []
        for r in rows:
            if r.status not in ("approved", "pending"):
                continue
            info = post_info(r)
            parts = info["parts"]
            groups = group_parts(parts)
            named = [g for g in groups if g["name"]]
            eds = editions_by_listing.get(r.id, [])
            has_cover = bool(r.images) or bool(getattr(r, "gallery_media", None))
            title = str(r.title or "")
            split_needed = len(parts) > 1 and len(named) >= 2 and not eds
            base_item = {
                "id": r.id, "slug": r.slug, "kind": r.kind, "status": r.status,
                "title": title, "handle": info["handle"], "post_url": info["post_url"],
                "source": str(r.source_site_name or ""), "source_url": str(r.source_site_url or "")[:160],
                "steam_appid": r.steam_appid, "cover": has_cover,
                "tags": list(r.tags or []), "body_len": len(str(r.body or "")),
                "file_size": str(r.file_size_label or ""),
                "parts_n": len(parts), "editions_n": len(eds),
                "groups": [{"name": g["name"], "n": len(g["parts"]), "how": g["how"]} for g in groups],
                "parts": [{"label": p["label"], "url": p["url"][:160], "crack": p["crack"], "size": p["size"]} for p in parts][:20],
            }
            if split_needed:
                base_item["needs_split"] = True
                all_split.append(base_item)
            elif len(parts) > 1 and not eds:
                base_item["mixed_ungrouped"] = True
                all_multi.append(base_item)
            if r.kind == "game" and len(parts) > 1:
                games_info.append({k: base_item[k] for k in ("id", "title", "kind", "status", "source", "parts_n", "editions_n", "groups", "parts")})
            if not info["is_tg"]:
                continue
            if split_needed:
                need_split.append(base_item)
            if r.status == "pending":
                pending_post.append(base_item)
            else:
                approved_post.append(base_item)
            audit_items.append(base_item)

        audit = {
            "at": datetime.datetime.utcnow().isoformat() + "Z",
            "counts": counts,
            "total_listings": len(rows),
            "telegram_sources": [{"id": s.id, "name": s.name, "url": s.url, "kind": s.kind, "active": bool(s.is_active)}
                                 for s in sources if "t.me" in str(s.url or "").lower()],
            "post_listings": len(audit_items),
            "post_by_status_kind": {},
            "need_split_post": len(need_split),
            "need_split_post_ids": [x["id"] for x in need_split],
            "split_candidates_all": len(all_split),
            "split_candidates_ids": [x["id"] for x in all_split],
            "split_candidates_by_kind_status": {},
            "split_candidate_samples": [{"id": x["id"], "title": x["title"], "kind": x["kind"], "status": x["status"],
                                         "source": x["source"], "groups": x["groups"], "parts": x["parts"]} for x in all_split[:60]],
            "multi_ungrouped_all": len(all_multi),
            "multi_ungrouped_by_kind_status": {},
            "multi_ungrouped_samples": [{"id": x["id"], "title": x["title"], "kind": x["kind"], "status": x["status"],
                                         "source": x["source"], "parts": x["parts"]} for x in all_multi[:40]],
            "games_multi_parts": games_info[:40],
            "pending_without_cover": [x["id"] for x in pending_post if not x["cover"]],
            "pending_without_appid": [x["id"] for x in pending_post if not x["steam_appid"]],
            "approved_without_cover": [x["id"] for x in approved_post if not x["cover"]],
            "approved_without_appid": [x["id"] for x in approved_post if not x["steam_appid"]],
            "samples_need_split": [{"id": x["id"], "title": x["title"], "kind": x["kind"], "status": x["status"],
                                    "groups": x["groups"], "parts": x["parts"]} for x in need_split[:12]],
            "samples_multi_ungrouped": [{"id": x["id"], "title": x["title"], "kind": x["kind"], "status": x["status"],
                                         "parts": x["parts"]} for x in audit_items if x.get("mixed_ungrouped")][:20],
            "pending_titles": [{"id": x["id"], "title": x["title"], "kind": x["kind"], "cover": x["cover"],
                                "appid": x["steam_appid"], "handle": x["handle"], "parts_n": x["parts_n"]}
                               for x in pending_post[:60]],
            "pending_total": len(pending_post),
            "approved_post_total": len(approved_post),
        }
        for x in audit_items:
            key = "%s/%s" % (x["status"], x["kind"])
            audit["post_by_status_kind"][key] = audit["post_by_status_kind"].get(key, 0) + 1
        for x in all_split:
            key = "%s/%s" % (x["status"], x["kind"])
            audit["split_candidates_by_kind_status"][key] = audit["split_candidates_by_kind_status"].get(key, 0) + 1
        for x in all_multi:
            key = "%s/%s" % (x["status"], x["kind"])
            audit["multi_ungrouped_by_kind_status"][key] = audit["multi_ungrouped_by_kind_status"].get(key, 0) + 1

        if mode == "apply":
            now = datetime.datetime.utcnow()
            out = {"mode": "apply", "at": now.isoformat() + "Z", "ok": True, "changed": [], "skipped": [], "errors": []}
            for r in rows:
                if r.status not in ("approved", "pending"):
                    continue
                if editions_by_listing.get(r.id):
                    continue
                info = post_info(r)
                parts = info["parts"]
                if len(parts) < 2:
                    continue
                groups = group_parts(parts)
                named = [g for g in groups if g["name"]]
                if len(named) < 2:
                    continue
                if len(groups) > MAX_EDITIONS:
                    out["skipped"].append({"id": r.id, "title": r.title[:80], "reason": "too_many_groups",
                                           "groups": [g["name"] for g in groups]})
                    continue
                if any(not g["name"] for g in groups):
                    out["skipped"].append({"id": r.id, "title": r.title[:80], "reason": "unnamed_group_left",
                                           "groups": [g["name"] for g in groups]})
                    continue
                try:
                    seen_platforms = set()
                    made = []
                    for idx, g in enumerate(groups):
                        gname = canonical_crack(g["name"])
                        gparts = []
                        for p in g["parts"]:
                            np = {"label": p["label"], "url": p["url"]}
                            if p.get("size"):
                                np["size"] = p["size"]
                            np["crack"] = gname
                            gparts.append(np)
                        platform = platform_of(g)
                        title = title_for_group(g, gname)
                        version = version_for_group(g)
                        size_label = total_size_label(g["parts"])
                        is_default = platform not in seen_platforms
                        seen_platforms.add(platform)
                        ed = M.ListingEdition(
                            listing_id=r.id, kind="edition", platform=platform,
                            title=title[:120], version=(version or "")[:40],
                            size_label=(size_label or "")[:40],
                            file_format=(r.file_format or "")[:16], notes="",
                            download_parts=gparts,
                            archive_password=r.archive_password or "",
                            is_default=is_default, sort_order=idx)
                        db.add(ed)
                        made.append({"title": title, "platform": platform, "parts": len(gparts), "size": size_label,
                                     "version": version, "default": is_default})
                    r.download_parts = []
                    r.updated_at = now
                    db.commit()
                    out["changed"].append({"id": r.id, "title": str(r.title or "")[:80], "kind": r.kind,
                                           "status": r.status, "editions": made})
                except Exception as e:
                    db.rollback()
                    out["errors"].append("%s: %s: %s" % (r.id, type(e).__name__, str(e)[:160]))
            out["changed_n"] = len(out["changed"])
            out["skipped_n"] = len(out["skipped"])
            print("SRCAPPLY " + json.dumps(out, ensure_ascii=False, default=str), flush=True)
            print("B64ZIP:" + base64.b64encode(zlib.compress(json.dumps(out, ensure_ascii=False, default=str).encode("utf-8"), 9)).decode("ascii"), flush=True)
            return

        if mode == "dump":
            dump = {"at": audit["at"], "listings": [], "channel_posts": [], "channels": []}
            for r in rows:
                if r.status not in ("approved", "pending"):
                    continue
                dump["listings"].append({
                    "id": r.id, "slug": r.slug, "title": r.title, "kind": r.kind, "status": r.status,
                    "summary": r.summary, "description": r.description, "body": r.body,
                    "source_site_name": r.source_site_name, "source_site_url": r.source_site_url,
                    "source_id": r.source_id, "steam_appid": r.steam_appid,
                    "game_listing_id": r.game_listing_id, "version": r.version,
                    "file_size_label": r.file_size_label, "file_format": r.file_format,
                    "archive_password": r.archive_password,
                    "images": list(r.images or []), "gallery_media": list(r.gallery_media or []),
                    "tags": list(r.tags or []), "tags_pending": list(r.tags_pending or []),
                    "download_parts": list(r.download_parts or []),
                    "editions": [{"id": e.id, "kind": e.kind, "platform": e.platform, "title": e.title,
                                  "version": e.version, "size_label": e.size_label, "file_format": e.file_format,
                                  "notes": e.notes, "download_parts": list(e.download_parts or []),
                                  "archive_password": e.archive_password, "is_default": bool(e.is_default),
                                  "sort_order": e.sort_order} for e in editions_by_listing.get(r.id, [])],
                    "sources": [{"id": s.id, "name": s.name, "url": s.url} for s in
                                (src_by_id[sid] for sid in links_by_listing.get(r.id, []) if sid in src_by_id)],
                    "created_at": str(r.created_at), "published_at": str(r.published_at),
                })
            try:
                import time, urllib.parse
                from app.services import archive_search
                channel_map = {}
                for h, src in chan_handles.items():
                    m = CHAN_RE.match(str(getattr(src, "url", "") or "").strip())
                    handle = m.group(1) if m else h
                    channel_map[handle.lower()] = {"handle": handle, "name": getattr(src, "name", "") or handle, "url": getattr(src, "url", "")}
                for name in getattr(archive_search, "PUBLIC_CHANNELS", ()) or ():
                    if str(name).lower() not in channel_map:
                        channel_map[str(name).lower()] = {"handle": name, "name": name, "url": "https://t.me/%s" % name}
                proxy = os.environ.get("RIT_BOT_PROXY") or ""
                for key, meta in channel_map.items():
                    handle = meta["handle"] or key
                    dump["channels"].append({"handle": handle, "name": meta.get("name", ""), "url": meta.get("url", "")})
                    posts_by_id = {}
                    for q in (None, "فارسی ساز"):
                        page_url = "https://t.me/s/%s" % handle + ("?q=" + urllib.parse.quote(q) if q else "")
                        try:
                            html = archive_search.fetch_page_with_fallback(page_url, timeout=10, proxy=proxy)
                            for post in archive_search.parse_posts(html, channel=handle) or []:
                                pid = int(post.get("id") or 0)
                                if pid and pid not in posts_by_id:
                                    posts_by_id[pid] = post
                        except Exception as e:
                            dump.setdefault("channel_errors", []).append("%s: %s" % (handle, str(e)[:120]))
                        time.sleep(0.5)
                    for pid in sorted(posts_by_id):
                        post = posts_by_id[pid]
                        dump["channel_posts"].append({
                            "channel": handle, "source_name": meta.get("name", ""),
                            "id": pid, "url": post.get("url") or "https://t.me/%s/%d" % (handle, pid),
                            "text": post.get("text") or "",
                            "has_file": bool(post.get("file")), "has_link": bool(post.get("link")),
                            "is_list": bool(post.get("list")), "entries_n": len(post.get("entries") or []),
                        })
            except Exception as e:
                dump["channel_posts_error"] = type(e).__name__ + ": " + str(e)[:200]
            raw_dump = json.dumps(dump, ensure_ascii=False, default=str).encode("utf-8")
            print("B64ZIP:" + base64.b64encode(zlib.compress(raw_dump, 9)).decode("ascii"), flush=True)
            print(json.dumps({"mode": "dump", "listings": len(dump["listings"]),
                              "channel_posts": len(dump["channel_posts"]),
                              "channels": len(dump["channels"]), "bytes": len(raw_dump)}, ensure_ascii=False), flush=True)
            return

        compact = dict(audit)
        print("SRCAUDIT " + json.dumps(compact, ensure_ascii=False, default=str), flush=True)
        print("B64ZIP:" + base64.b64encode(zlib.compress(json.dumps(audit, ensure_ascii=False, default=str).encode("utf-8"), 9)).decode("ascii"), flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
