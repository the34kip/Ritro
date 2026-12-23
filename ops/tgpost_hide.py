"""Hide Telegram-channel-post فارسی‌ساز listings from the public site (bot-only).

Modes via OPS_ARG_B64 (plain or JSON):
  "" / "audit"   read-only: counts by status/kind, Telegram-post targets, ids
  "apply"        unpublish the approved Telegram-post localization listings:
                 status=unpublished, published_at=None, moderation_note starts with
                 MARKER; saves the previous state in app_settings MANIFEST_KEY
  "restore"      put the saved rows back exactly as they were (status, published_at,
                 moderation_note) from MANIFEST_KEY
  "verify"       counts after the change + whether the bot query still sees them
"""
import base64
import datetime
import json
import os
import re
import sys

sys.path.insert(0, "/app")

POST_RE = re.compile(r"https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/(\d+)", re.I)
CHAN_RE = re.compile(r"^https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/?$", re.I)
MARKER = "bot_only_tg_post"
MANIFEST_KEY = "tg_posts_hidden_20261223"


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
    if low in ("apply", "audit", "restore", "verify"):
        return {"mode": low}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"arg_raw": text[:120]}


def mapping(db, M):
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
    return src_by_id, chan_handles, links_by_listing


def post_info(row, src_by_id, chan_handles, links_by_listing):
    parts = row.download_parts or []
    post_url = ""
    for p in parts:
        u = str(p.get("url") or "") if isinstance(p, dict) else str(p or "")
        if POST_RE.match(u):
            post_url = u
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
                u = str(getattr(s, "url", "") or "").strip()
                m = CHAN_RE.match(u) or POST_RE.match(u)
                if m:
                    handle = m.group(1)
                    break
    if not handle and getattr(row, "source_id", None) in src_by_id:
        s = src_by_id[row.source_id]
        u = str(getattr(s, "url", "") or "").strip()
        m = CHAN_RE.match(u) or POST_RE.match(u)
        if m:
            handle = m.group(1)
    linked_src = [src_by_id[sid] for sid in links_by_listing.get(row.id, []) if sid in src_by_id]
    is_tg = bool(post_url) or bool(handle and handle.lower() in chan_handles) or \
        any("t.me" in str(getattr(s, "url", "") or "").lower() for s in linked_src) or \
        ("t.me" in str(row.source_site_url or "").lower())
    return {"post_url": post_url, "handle": handle, "is_tg": is_tg}


def is_target(row, info):
    return (str(row.status) == "approved" and str(row.kind) == "localization"
            and bool(info.get("is_tg")))


def summarize(db, M):
    src_by_id, chan_handles, links_by_listing = mapping(db, M)
    rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
    counts = {}
    tg_counts = {}
    targets = []
    tg_other = []
    for r in rows:
        key = "%s/%s" % (r.status, r.kind)
        counts[key] = counts.get(key, 0) + 1
        info = post_info(r, src_by_id, chan_handles, links_by_listing)
        if not info["is_tg"]:
            continue
        tkey = "%s/%s" % (r.status, r.kind)
        tg_counts[tkey] = tg_counts.get(tkey, 0) + 1
        if is_target(r, info):
            targets.append(r)
        elif r.status == "approved":
            tg_other.append({"id": r.id, "title": r.title, "kind": r.kind, "status": r.status})
    return {
        "counts": counts,
        "telegram_counts": tg_counts,
        "targets_n": len(targets),
        "target_ids": [r.id for r in targets],
        "target_handles": sorted({post_info(r, src_by_id, chan_handles, links_by_listing)["handle"] for r in targets}),
        "approved_telegram_other": tg_other,
        "approved_localizations": sum(1 for r in rows if r.status == "approved" and r.kind == "localization"),
        "hidden_marked": sum(1 for r in rows if str(r.moderation_note or "").startswith(MARKER)),
    }


def get_manifest(db, M):
    row = db.get(M.AppSetting, MANIFEST_KEY)
    if row is None or not row.value:
        return None
    try:
        return json.loads(row.value)
    except Exception:
        return None


def put_manifest(db, M, payload):
    now = datetime.datetime.now(datetime.timezone.utc)
    row = db.get(M.AppSetting, MANIFEST_KEY)
    value = json.dumps(payload, ensure_ascii=False, default=str)
    if row is None:
        row = M.AppSetting(key=MANIFEST_KEY, value=value, updated_at=now)
        db.add(row)
    else:
        row.value = value
        row.updated_at = now


def main():
    a = arg()
    mode = str(a.get("mode") or "audit").lower()
    from app.db.session import SessionLocal
    from app import models as M

    db = SessionLocal()
    try:
        if mode == "apply":
            src_by_id, chan_handles, links_by_listing = mapping(db, M)
            rows = db.query(M.DownloadListing).order_by(M.DownloadListing.id).all()
            targets = [r for r in rows
                       if is_target(r, post_info(r, src_by_id, chan_handles, links_by_listing))]
            only_ids = a.get("ids")
            if isinstance(only_ids, list) and only_ids:
                wanted = {int(x) for x in only_ids}
                targets = [r for r in targets if r.id in wanted]
            now = datetime.datetime.now(datetime.timezone.utc)
            prev = get_manifest(db, M) or {"items": []}
            kept = {int(x["id"]): x for x in prev.get("items", []) if isinstance(x, dict) and x.get("id")}
            changed = []
            for r in targets:
                if r.id not in kept:
                    kept[r.id] = {
                        "id": r.id, "title": r.title, "slug": r.slug,
                        "status": str(r.status),
                        "published_at": r.published_at.isoformat() if r.published_at else None,
                        "moderation_note": str(r.moderation_note or ""),
                    }
                r.status = "unpublished"
                r.published_at = None
                note = str(r.moderation_note or "")
                r.moderation_note = (MARKER if not note else MARKER + " | " + note)[:500]
                r.updated_at = now
                changed.append(r.id)
            manifest = {
                "at": now.isoformat(),
                "reason": "owner 2026-12-23: telegram channel-post localizations are bot-only, hidden on site",
                "items": sorted(kept.values(), key=lambda x: int(x["id"])),
            }
            put_manifest(db, M, manifest)
            try:
                db.add(M.AuditLog(
                    user_id=None, action="download.unpublish",
                    detail=("tg-post hide batch: %d listings -> unpublished (ids %s..%s)"
                            % (len(changed), min(changed) if changed else 0, max(changed) if changed else 0))[:300]))
            except Exception:
                pass
            db.commit()
            out = {"mode": "apply", "ok": True, "changed_n": len(changed), "changed_ids": changed,
                   "manifest_items": len(manifest["items"]),
                   "summary": summarize(db, M)}
            print("TGHIDE " + json.dumps(out, ensure_ascii=False, default=str), flush=True)
            return

        if mode == "restore":
            manifest = get_manifest(db, M)
            if not manifest:
                print("TGHIDE " + json.dumps({"mode": "restore", "ok": False, "error": "no manifest"}), flush=True)
                return
            now = datetime.datetime.now(datetime.timezone.utc)
            restored = []
            missing = []
            for item in manifest.get("items", []):
                r = db.get(M.DownloadListing, int(item["id"]))
                if r is None:
                    missing.append(item["id"])
                    continue
                r.status = item.get("status") or "approved"
                pa = item.get("published_at")
                if pa:
                    try:
                        r.published_at = datetime.datetime.fromisoformat(pa)
                    except Exception:
                        r.published_at = None
                else:
                    r.published_at = None
                r.moderation_note = str(item.get("moderation_note") or "")[:500]
                r.updated_at = now
                restored.append(r.id)
            db.commit()
            out = {"mode": "restore", "ok": True, "restored_n": len(restored), "restored_ids": restored,
                   "missing": missing, "summary": summarize(db, M)}
            print("TGHIDE " + json.dumps(out, ensure_ascii=False, default=str), flush=True)
            return

        out = {"mode": mode, "ok": True, "summary": summarize(db, M)}
        if mode == "verify":
            try:
                from app.services import rit_bot
                hidden_ids = set()
                mrow = get_manifest(db, M)
                if mrow:
                    hidden_ids = {int(x["id"]) for x in mrow.get("items", [])}
                visible = rit_bot.localization_rows(db, rit_bot.SEARCH_WINDOW)
                vis_ids = {int(r.id) for r in visible}
                out["bot_visible_n"] = len(vis_ids)
                out["bot_sees_hidden_n"] = len(hidden_ids & vis_ids)
                out["bot_missing_hidden_ids"] = sorted(hidden_ids - vis_ids)
                approved_rows = db.query(M.DownloadListing).filter(
                    M.DownloadListing.status == "approved",
                    M.DownloadListing.kind == "localization").all()
                src_by_id, chan_handles, links_by_listing = mapping(db, M)
                still_tg = [r.id for r in approved_rows
                            if post_info(r, src_by_id, chan_handles, links_by_listing)["is_tg"]]
                out["public_telegram_localizations_left"] = still_tg
            except Exception as e:
                out["verify_error"] = type(e).__name__ + ": " + str(e)[:200]
        print("TGHIDE " + json.dumps(out, ensure_ascii=False, default=str), flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
