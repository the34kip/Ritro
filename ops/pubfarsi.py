"""Publish pending farsi-saz listings 37-107 on RitroHub with verified downloads + steam covers.
Usage: pubfarsi.py --dump-pending /tmp/pending.json | --apply /tmp/verified.json
"""
import sys, json, os, base64, zlib, re, time, difflib, unicodedata
import urllib.request, urllib.parse, urllib.error, socket
sys.path.insert(0, "/app")
socket.setdefaulttimeout(10)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
STEAM_COVER = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900.jpg"

NOISE_WORDS = {
    "بازي", "بازی", "فارسی\u200cساز", "فارسی ساز", "ساز", "ساسی", "شده", "کامل", "مطلق", "براي", "برای",
    "کامپیوتر", "پی", "سی", "کانال", "ربات", "تلگرام", "دانلود", "رایگان", "نسخه", "جدید", "هاي", "های",
    "ما", "در", "از", "با", "این", "را", "و", "به", "تو", "او", "رو", "که", "یه", "یک",
}
GENERIC_GAMES = {"بازی", "فارسی ساز", "فارسی\u200cساز", "ترجمه", "کام", "بازی ها", "بازیهای فارسی ساز"}
ALIASES = {
    "هالونایت": "hollow knight", "هالو نایت": "hollow knight", "سایبرپانک": "cyberpunk", "سایبر پانک": "cyberpunk",
    "الدن رینگ": "elden ring", "الدن": "elden ring", "دارک سولز": "dark souls", "رد دد": "red dead",
    "ماینکرفت": "minecraft", "ویچر": "witcher", "اسکایریم": "skyrim", "رپو": "repo", "ریپو": "repo",
    "جی تی ای": "gta", "جیتیا": "gta", "تیراریا": "terraria", "تراریا": "terraria", "گرند اتو": "gta",
    "فورتنایت": "fortnite", "کالاف": "call of duty", "بتل": "battlefield", "پابجی": "pubg",
    "رزیدنت": "resident evil", "گاد اف وار": "god of war", "اسپایدرمن": "spider-man",
}
POST_RE = re.compile(r"https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/(\d+)", re.I)
CHAN_RE = re.compile(r"^https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/?$", re.I)


def fold(text):
    v = unicodedata.normalize("NFKC", str(text or ""))
    return v.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")


def norm(text):
    v = fold(text).lower()
    v = re.sub(r"[\u200c\u200f\u200e]", " ", v)
    v = re.sub(r"[^\w\u0600-\u06ff]+", " ", v)
    return " ".join(v.split())


def fmt(text):
    return re.sub(r"\s+", "", norm(text))


def game_from_title(t):
    s = fold(t).replace("🔻", " ").replace("🔺", " ")
    s = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]+", " ", s)
    s = re.sub(r"^(?:[^\w\u0600-\u06ff]+)", "", s).strip()
    s = re.sub(r"^(?:فارسی[\s\u200c-]*ساز(?:ی)?|ترجمه[\s\u200c]*فارسی|فارسی|زیرنویس[\s\u200c]*فارسی)(?:\s*بازی)?\s*[:\-–|]?\s*", "", s)
    s = re.split(r"\s+(?:برای|مخصوص|روی|در)\s+", s)[0]
    s = re.sub(r"[\(\)\[\]{}«»\"']", " ", s)
    s = re.sub(r"\b(PC|PS4|PS5|PS3|XBOX|ANDROID|IOS|MOBILE|v\d[\d.]*|Update|Build)\b", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -*_:،,.")
    return s[:80].strip()


def title_clean(t):
    s = fold(t)
    s = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]+", " ", s)
    s = s.replace("🔻", " ").replace("🔺", " ")
    s = re.sub(r"\s+", " ", s).strip(" -_:|،,.")
    return s[:120]


def game_noisy(game):
    k = norm(game)
    if not k or len(k) < 2:
        return True
    if k in {norm(x) for x in GENERIC_GAMES}:
        return True
    words = k.split()
    return all(w in {norm(x) for x in NOISE_WORDS} for w in words)


def clean_body(text, game, source_name):
    lines = []
    for raw in fold(text).split("\n"):
        line = " ".join(raw.split()).strip()
        if not line:
            continue
        if line.startswith(("@", "http://", "https://", "t.me/")):
            continue
        if re.search(r"(تبلیغ|رپورتاژ|عضو کانال|جوین|کرک شده|جی تی ای)", line) and len(line) < 80:
            continue
        lines.append(line)
    body = "\n".join(lines).strip()
    if len(body) < 25:
        body = (f"فارسی\u200cساز بازی {game} از {source_name}. "
                f"این نسخه در کانال تلگرام {source_name} منتشر شده؛ پست منبع را برای دانلود ببینید.")
    return body[:3000]


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def url_ok_image(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/*,*/*;q=0.8"})
        with urllib.request.urlopen(req, timeout=8) as r:
            ct = (r.headers.get("Content-Type") or "").lower()
            r.read(64)
            return r.status == 200 and ct.startswith("image/")
    except Exception:
        return None


def steam_lookup(game):
    q = game
    fq = fmt(game)
    for fa, en in ALIASES.items():
        if fmt(fa) and fmt(fa) in fq:
            q = en + " " + re.sub(r"[\u0600-\u06FF]", " ", game)
            break
    try:
        res = http_json("https://store.steampowered.com/api/storesearch/?term=" + urllib.parse.quote(q) + "&cc=US&l=english")
    except Exception as e:
        return {"error": "storesearch:" + type(e).__name__}
    items = res.get("items") or []
    best = None
    for it in items[:10]:
        if it.get("type") != "app":
            continue
        name = str(it.get("name") or "")
        cand = fmt(game)
        for fa, en in ALIASES.items():
            if fmt(fa) and fmt(fa) in cand:
                cand = re.sub(r"[\u0600-\u06ff]", "", cand).strip() or fmt(en)
        ratio = difflib.SequenceMatcher(None, cand, fmt(name)).ratio()
        if best is None or ratio > best[0]:
            best = (ratio, it)
    if not best or best[0] < 0.62:
        return {"error": "no_match"}
    ratio, it = best
    appid = int(it["id"])
    cover = STEAM_COVER.format(appid)
    screens = []
    try:
        det = http_json(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=US&l=english&filters=basic,screenshots")
        d = (det.get(str(appid)) or {}).get("data") or {}
        screens = [s.get("path_full") for s in (d.get("screenshots") or []) if s.get("path_full")][:6]
    except Exception:
        pass
    return {"appid": appid, "match": round(ratio, 3), "name": it.get("name"), "cover": cover, "screens": screens}


def post_handle(url):
    m = POST_RE.search(str(url or ""))
    return m.group(1) if m else ""


def post_url_of(row, links_by_listing, source_by_id):
    for p in (row.download_parts or []):
        u = str((p or {}).get("url") or "")
        m = POST_RE.search(u)
        if m:
            return m.group(0)
    m = POST_RE.search(str(row.source_site_url or ""))
    if m:
        return m.group(0)
    m = POST_RE.search(str(row.body or ""))
    if m:
        return m.group(0)
    for sid in links_by_listing.get(row.id, []):
        s = source_by_id.get(sid)
        if s is not None:
            mm = POST_RE.search(str(s.url or ""))
            if mm:
                return mm.group(0)
    return ""


def describe(row, links_by_listing, source_by_id):
    pu = post_url_of(row, links_by_listing, source_by_id)
    handle = post_handle(pu)
    if not handle:
        for sid in links_by_listing.get(row.id, []):
            s = source_by_id.get(sid)
            if s is not None:
                m = CHAN_RE.match(str(s.url or "").strip()) or POST_RE.match(str(s.url or "").strip())
                if m:
                    handle = m.group(1)
                    break
    if not handle and row.source_id and row.source_id in source_by_id:
        s = source_by_id[row.source_id]
        m = CHAN_RE.match(str(s.url or "").strip()) or POST_RE.match(str(s.url or "").strip())
        if m:
            handle = m.group(1)
    return {"post_url": pu, "handle": handle or "", "game": game_from_title(row.title or "")}


def load_state(db, M, func):
    actor = db.query(M.User).filter(func.lower(M.User.username) == "pally").first()
    if actor is None:
        actor = db.query(M.User).filter(M.User.role.in_(("owner", "admin"))).order_by(M.User.id.asc()).first()
    sources = db.query(M.SourceSite).all()
    source_by_handle = {}
    for s in sources:
        u = (s.url or "").strip()
        m = CHAN_RE.match(u) or POST_RE.match(u)
        if m:
            source_by_handle.setdefault(m.group(1).lower(), s)
    source_by_id = {s.id: s for s in sources}
    links_by_listing = {}
    for l in db.query(M.ListingSource).all():
        links_by_listing.setdefault(l.listing_id, []).append(l.source_id)
    rows = db.query(M.DownloadListing).filter(M.DownloadListing.status == "pending",
                                              M.DownloadListing.id >= 37).order_by(M.DownloadListing.id).all()
    rows = [r for r in rows if r.id <= 107 or r.kind == "localization"]
    cand = [(r, describe(r, links_by_listing, source_by_id)) for r in rows]
    return actor, sources, source_by_handle, source_by_id, links_by_listing, cand


def dump_pending(path):
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func
    db = SessionLocal()
    try:
        _, _, _, _, _, cand = load_state(db, M, func)
        items = []
        for r, info in cand:
            items.append({"id": r.id, "title": (r.title or "")[:120], "post_url": info["post_url"],
                          "handle": info["handle"], "game": info["game"]})
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"items": items}, fh, ensure_ascii=False)
        print(json.dumps({"pending": len(items), "with_post_url": sum(1 for i in items if i["post_url"]),
                          "sample": items[:5]}, ensure_ascii=False))
    finally:
        db.close()


def apply_verified(path):
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func
    import datetime as dt

    verified = {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        verified = data.get("results") if isinstance(data, dict) else {}
        if not isinstance(verified, dict):
            verified = {}
    except Exception as e:
        print(json.dumps({"ok": False, "error": "bad verified file: " + repr(e)}))
        return

    out = {"ok": True, "published": [], "skipped": [], "verified_ok": sum(1 for v in verified.values() if v.get("ok")),
           "verified_bad": sum(1 for v in verified.values() if not v.get("ok")),
           "steam": {"found": 0, "notfound": 0, "errors": 0, "noimg": 0}, "errors": []}
    db = SessionLocal()
    try:
        actor, sources, source_by_handle, source_by_id, links_by_listing, cand = load_state(db, M, func)
        if actor is None:
            out["ok"] = False
            out["errors"].append("no admin actor")
            return print_out(out)
        actor_id = actor.id
        approved = db.query(M.DownloadListing).filter(M.DownloadListing.status == "approved").all()
        seen_post = set()
        seen_key = set()
        for r in approved:
            pu = post_url_of(r, links_by_listing, source_by_id)
            if pu:
                seen_post.add(pu)
            g = game_from_title(r.title or "")
            if pu and g:
                seen_key.add((post_handle(pu).lower(), norm(g)))

        usable = []
        for r, info in cand:
            if info["handle"] and info["game"] and not game_noisy(info["game"]) and info["post_url"]:
                usable.append((r, info))
        groups = {}
        for r, info in usable:
            groups.setdefault((info["handle"].lower(), norm(info["game"])), []).append((r, info))
        dup_pick = {}
        for key, items in groups.items():
            items.sort(key=lambda t: (-len((t[0].body or "")), -t[0].id))
            for extra, _ in items[1:]:
                dup_pick[extra.id] = key

        steam_cache = {}
        for r, info in cand:
            rid = r.id
            post_url, handle, game = info["post_url"], info["handle"], info["game"]
            v = verified.get(post_url) if post_url else None
            reason = None
            if not post_url:
                reason = "no_post_link"
            elif not game or game_noisy(game):
                reason = "noisy_or_no_game"
            elif v is None:
                reason = "not_verified"
            elif not v.get("ok"):
                reason = "download_unreachable:" + str(v.get("reason") or "bad")
            elif rid in dup_pick:
                reason = "duplicate_in_batch"
            elif post_url in seen_post:
                reason = "duplicate_of_published_post"
            elif handle and (handle.lower(), norm(game)) in seen_key:
                reason = "duplicate_of_published_game"
            src = source_by_handle.get((handle or "").lower())
            if reason is None and src is None:
                reason = "no_source_entry"
            if reason is not None:
                out["skipped"].append({"id": rid, "reason": reason, "title": (r.title or "")[:90]})
                continue
            try:
                title = title_clean(r.title or "") or f"فارسی\u200cساز {game}"
                if len(title) < 3:
                    title = f"فارسی\u200cساز {game}"
                body = clean_body(r.body or r.description or r.summary or "", game, src.name or "")
                has_file = bool(v.get("has_file"))
                part_label = "فایل در کانال تلگرام" if has_file else "پست در کانال تلگرام"
                parts = list(r.download_parts or [])
                if not any(str((p or {}).get("url") or "") == post_url for p in parts):
                    parts.insert(0, {"label": part_label, "url": post_url})
                tags = list(r.tags or [])
                if not any("فارسی" in fold(t) for t in tags):
                    tags.insert(0, "فارسی\u200cساز")
                if game and len(game) <= 40 and game not in tags:
                    tags.append(game)
                tags = list(dict.fromkeys([t for t in tags if t]))

                cover = None
                shots = []
                gkey = norm(game)
                if gkey not in steam_cache:
                    steam_cache[gkey] = steam_lookup(game)
                st = steam_cache[gkey]
                if st.get("error"):
                    out["steam"]["errors" if ":" in st["error"] else "notfound"] += 1
                else:
                    cover_ok = url_ok_image(st["cover"])
                    if cover_ok:
                        cover = st["cover"]
                        shots = [u for u in (st.get("screens") or []) if url_ok_image(u)]
                    elif cover_ok is None:
                        out["steam"]["errors"] += 1
                    else:
                        out["steam"]["noimg"] += 1
                if cover:
                    out["steam"]["found"] += 1
                    r.images = [cover]
                    r.gallery_media = [{"kind": "image", "url": u, "orientation": "landscape"} for u in shots]
                    try:
                        r.steam_appid = st.get("appid")
                    except Exception:
                        pass

                now = dt.datetime.now(dt.timezone.utc)
                r.title = title[:120]
                r.kind = "localization"
                r.body = body
                r.summary = (r.summary or body[:240]).strip()[:240]
                r.description = (r.description or body[:600]).strip()[:600]
                r.download_parts = parts
                r.tags = tags
                r.tags_pending = [t for t in (r.tags_pending or []) if t not in tags]
                r.status = "approved"
                r.published_at = r.published_at or now
                r.reviewed_by_id = actor_id
                r.updated_at = now
                r.source_site_url = r.source_site_url or post_url or (src.url or "")
                if not r.source_id:
                    r.source_id = src.id
                if not r.source_site_name:
                    r.source_site_name = src.name or ""
                if not (r.moderation_note or "").strip():
                    r.moderation_note = "انتشار خودکار فارسی\u200cسازهای تلگرامی"
                if src.id not in links_by_listing.get(rid, []):
                    db.add(M.ListingSource(listing_id=rid, source_id=src.id, sort_order=0))
                    links_by_listing.setdefault(rid, []).append(src.id)
                seen_post.add(post_url)
                seen_key.add((handle.lower(), norm(game)))
                out["published"].append({"id": rid, "game": game, "cover": bool(cover), "shots": len(shots),
                                         "source": src.name, "title": title[:80]})
            except Exception as e:
                db.rollback()
                out["errors"].append(f"{rid}: {type(e).__name__}: {e}")
                continue
        try:
            from app.services.tags import recount_tags
            recount_tags(db)
        except Exception as e:
            out.setdefault("warns", []).append("recount:" + repr(e))
        db.commit()
        export = build_export(db, M)
        out["export_count"] = export["count"]
        out["export_samples"] = [{"title": i["title"], "game": i["game"], "post_url": i["post_url"]} for i in export["items"][:8]]
        out["export"] = export
    finally:
        try:
            db.close()
        except Exception:
            pass
    print_out(out)


def build_export(db, M):
    from app.services import urls as site_urls
    rows = (db.query(M.DownloadListing)
            .filter(M.DownloadListing.status == "approved", M.DownloadListing.kind == "localization")
            .order_by(M.DownloadListing.id.desc()).limit(1000).all())
    links = {}
    for l in db.query(M.ListingSource).all():
        links.setdefault(l.listing_id, []).append(l.source_id)
    srcs = {s.id: s for s in db.query(M.SourceSite).all()}
    items = []
    for row in rows:
        pu = post_url_of(row, links, srcs)
        if not pu:
            continue
        game = game_from_title(row.title or "") or row.title or ""
        src = None
        for sid in links.get(row.id, []):
            c = srcs.get(sid)
            if c is not None and getattr(c, "kind", "") == "source":
                src = c
                break
        if src is None and row.source_id in srcs:
            src = srcs[row.source_id]
        parts = list(row.download_parts or [])
        has_file = any("فایل" in str((p or {}).get("label") or "") for p in parts)
        body_text = f"{row.title or ''} {row.body or ''}"
        try:
            path_url = "https://ritrohub.ir" + site_urls.listing_path(row)
        except Exception:
            path_url = f"https://ritrohub.ir/{row.id}"
        items.append({
            "id": int(row.id), "title": str(row.title or "").strip(), "game": game,
            "tags": list(row.tags or []), "size": str(row.file_size_label or ""),
            "url": path_url, "post_url": pu,
            "source": (src.name if src is not None else (row.source_site_name or "")),
            "source_url": (src.url if src is not None else (row.source_site_url or "")),
            "has_link": True, "has_file": has_file, "has_cracked": ("کرک" in body_text),
            "is_release": True,
            "published_at": int(row.published_at.timestamp()) if row.published_at else 0,
        })
    return {"version": 2, "updated_at": int(time.time()), "count": len(items), "items": items}


def print_out(out):
    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"))


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "--dump-pending":
        dump_pending(args[1])
    elif len(args) >= 2 and args[0] == "--apply":
        apply_verified(args[1])
    else:
        print("usage: pubfarsi.py --dump-pending FILE | --apply FILE")
