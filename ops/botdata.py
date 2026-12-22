"""Build Bot/data/rit_bot_site_library.json from verified Telegram channel releases (no site publishing).
Also reverts any of listings 37-107 that were published, back to pending.
Usage: botdata.py /tmp/verified.json
"""
import sys, json, base64, zlib, re, time, unicodedata
sys.path.insert(0, "/app")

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
    return re.sub(r"\s+", " ", s).strip(" -_:|،,.")[:120]


def post_url_of(row, links_by_listing, source_by_id):
    for p in (row.download_parts or []):
        m = POST_RE.search(str((p or {}).get("url") or ""))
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


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from app.services import urls as site_urls

    verified = {}
    try:
        with open(sys.argv[1], encoding="utf-8") as fh:
            verified = (json.load(fh) or {}).get("results") or {}
    except Exception as e:
        print(json.dumps({"ok": False, "error": repr(e)}))
        return

    db = SessionLocal()
    out = {"ok": True}
    try:
        sources = db.query(M.SourceSite).all()
        source_by_id = {s.id: s for s in sources}
        source_by_handle = {}
        for s in sources:
            u = (s.url or "").strip()
            m = CHAN_RE.match(u) or POST_RE.match(u)
            if m:
                source_by_handle.setdefault(m.group(1).lower(), s)
        links = {}
        for l in db.query(M.ListingSource).all():
            links.setdefault(l.listing_id, []).append(l.source_id)

        reverted = []
        rows_all = db.query(M.DownloadListing).filter(M.DownloadListing.id >= 37, M.DownloadListing.id <= 107).all()
        for r in rows_all:
            if r.status == "approved":
                r.status = "pending"
                r.published_at = None
                reverted.append(r.id)
        if reverted:
            db.commit()
        out["reverted"] = reverted

        now = int(time.time())
        items = []
        seen_ids = set()
        for row in (db.query(M.DownloadListing)
                    .filter(M.DownloadListing.status == "approved", M.DownloadListing.kind == "localization")
                    .order_by(M.DownloadListing.id.desc()).limit(1000).all()):
            pu = post_url_of(row, links, source_by_id)
            if not pu:
                continue
            game = game_from_title(row.title or "") or row.title or ""
            src = None
            for sid in links.get(row.id, []):
                c = source_by_id.get(sid)
                if c is not None and getattr(c, "kind", "") == "source":
                    src = c
                    break
            if src is None and row.source_id in source_by_id:
                src = source_by_id[row.source_id]
            parts = list(row.download_parts or [])
            items.append({
                "id": int(row.id), "title": str(row.title or "").strip(), "game": game,
                "tags": list(row.tags or []), "size": str(row.file_size_label or ""),
                "url": "https://ritrohub.ir" + site_urls.listing_path(row),
                "post_url": pu,
                "source": (src.name if src is not None else (row.source_site_name or "")),
                "source_url": (src.url if src is not None else (row.source_site_url or "")),
                "has_link": True,
                "has_file": any("فایل" in str((p or {}).get("label") or "") for p in parts),
                "has_cracked": ("کرک" in f"{row.title or ''} {row.body or ''}"),
                "is_release": True,
                "published_at": int(row.published_at.timestamp()) if row.published_at else 0,
            })
            seen_ids.add(int(row.id))

        took = 0
        skipped = []
        for row in rows_all:
            if int(row.id) in seen_ids or row.status != "pending":
                continue
            pu = post_url_of(row, links, source_by_id)
            if not pu:
                skipped.append({"id": row.id, "reason": "no_post_link"})
                continue
            v = verified.get(pu)
            if not v or not v.get("ok"):
                skipped.append({"id": row.id, "reason": "unverified:" + str((v or {}).get("reason") or "missing")})
                continue
            handle = ""
            m = POST_RE.search(pu)
            if m:
                handle = m.group(1)
            src = source_by_handle.get(handle.lower())
            src_name = src.name if src is not None else (row.source_site_name or handle)
            src_url = src.url if src is not None else (("https://t.me/" + handle) if handle else "")
            title = title_clean(row.title or "")
            game = game_from_title(title)
            if not game:
                game = re.sub(r"^(?:فارسی[\s\u200c-]*ساز|ترجمه[\s\u200c]*فارسی)[\s:]*", "", title).strip() or title
            body_text = f"{title} {row.body or ''}"
            tags = list(row.tags or [])
            if game and game not in tags and len(game) <= 40:
                tags.append(game)
            items.append({
                "id": int(row.id), "title": title, "game": game,
                "tags": tags, "size": str(row.file_size_label or ""),
                "url": "https://ritrohub.ir",
                "post_url": pu,
                "source": src_name,
                "source_url": src_url,
                "has_link": True,
                "has_file": bool(v.get("has_file")),
                "has_cracked": ("کرک" in body_text),
                "is_release": True,
                "published_at": int(row.created_at.timestamp()) if getattr(row, "created_at", None) else now,
            })
            took += 1
            seen_ids.add(int(row.id))

        export = {"version": 2, "updated_at": now, "count": len(items), "items": items}
        out["export_count"] = len(items)
        out["channel_added"] = took
        out["skipped"] = skipped
        out["skipped_count"] = len(skipped)
        out["verified_ok"] = sum(1 for v in verified.values() if v.get("ok"))
        out["samples"] = [{"id": i["id"], "title": i["title"], "game": i["game"], "post_url": i["post_url"], "source": i["source"]} for i in items[:10]]
        out["export"] = export
    finally:
        try:
            db.close()
        except Exception:
            pass
    raw = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
    print("B64ZIP:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii"))


if __name__ == "__main__":
    main()
