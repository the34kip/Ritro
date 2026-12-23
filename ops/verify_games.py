"""Verify the game listings the crawler created, and approve the ones that pass.

Runs inside ritro1-api-1:
  docker cp ops/verify_games.py ritro1-api-1:/tmp/verify_games.py
  docker exec -e PYTHONPATH=/app -w /app -e OPS_ARG_B64=<b64 json> ritro1-api-1 python /tmp/verify_games.py

ARG (base64 JSON): {"mode":"check"|"approve","hours":3,"ids":[],"limit":30}
A listing passes when: at least one download part answers with 2xx/3xx, it has an
http(s) cover image, and its title/summary/description carry Persian text.
Prints VERIFY_JSON:<json> with per-listing results.
"""
import base64
import json
import os
import sys
import traceback

sys.path.insert(0, "/app")

ARGS = {}
if os.environ.get("OPS_ARG_B64"):
    try:
        ARGS = json.loads(base64.b64decode(os.environ["OPS_ARG_B64"]).decode("utf-8"))
    except Exception:
        ARGS = {}
MODE = str(ARGS.get("mode") or "check")
HOURS = float(ARGS.get("hours") or 3)
IDS = [int(x) for x in (ARGS.get("ids") or [])]
LIMIT = int(ARGS.get("limit") or 30)


def persian_len(text):
    return sum(1 for ch in str(text or "") if "\u0600" <= ch <= "\u06ff")


def probe(url):
    try:
        from app.services import link_check
        fn = getattr(link_check, "probe_link", None)
        if fn:
            res = fn(url, timeout=10) or {}
            return bool(res.get("ok")), int(res.get("status") or 0)
    except Exception:
        pass
    return False, 0


def main():
    out = {"mode": MODE, "checked": 0, "ready": [], "failed": [], "approved": [], "errors": []}
    try:
        from datetime import datetime, timedelta, timezone
        from sqlalchemy import func
        from app.db.session import SessionLocal
        from app import models as M

        db = SessionLocal()
        try:
            q = db.query(M.DownloadListing).filter(M.DownloadListing.kind == "game")
            if IDS:
                q = q.filter(M.DownloadListing.id.in_(IDS))
            else:
                since = datetime.now(timezone.utc) - timedelta(hours=HOURS)
                q = q.filter(M.DownloadListing.status == "pending").filter(M.DownloadListing.created_at >= since)
            rows = q.order_by(M.DownloadListing.id.desc()).limit(LIMIT).all()
            out["checked"] = len(rows)
            for r in rows:
                reasons = []
                parts = [str((p or {}).get("url") or "") for p in (r.download_parts or []) if isinstance(p, dict)]
                parts = [p for p in parts if p.startswith("http")]
                live = ""
                for p in parts[:6]:
                    ok, _st = probe(p)
                    if ok:
                        live = p
                        break
                if not live:
                    reasons.append("no_live_download_link")
                imgs = [str(x) for x in (r.images or []) if str(x).startswith("http")]
                if not imgs:
                    reasons.append("no_cover")
                text = " ".join(str(x or "") for x in (r.title, r.summary, r.description))
                if persian_len(text) < 20:
                    reasons.append("no_persian_text")
                item = {
                    "id": r.id, "title": r.title, "slug": r.slug, "status": r.status,
                    "site": r.source_site_name, "steam_appid": r.steam_appid,
                    "parts": len(parts), "live": live[:140], "cover": (imgs[0][:140] if imgs else ""),
                    "persian_chars": persian_len(text), "reasons": reasons,
                }
                if reasons:
                    out["failed"].append(item)
                    continue
                out["ready"].append(item)
                if MODE == "approve":
                    r.status = "approved"
                    r.moderation_note = ""
                    out["approved"].append(r.id)
            if MODE == "approve" and out["approved"]:
                db.commit()
            counts = {}
            for stt, n in db.query(M.DownloadListing.status, func.count()).group_by(M.DownloadListing.status).all():
                counts[str(stt)] = int(n)
            out["counts"] = counts
        finally:
            db.close()
    except Exception as exc:
        out["errors"].append(f"{type(exc).__name__}: {exc}")
        out["trace"] = traceback.format_exc()[-1200:]
    print("VERIFY_JSON:" + json.dumps(out, ensure_ascii=False, default=str), flush=True)


if __name__ == "__main__":
    main()
