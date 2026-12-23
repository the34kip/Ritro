"""Patch the live API container's rit_bot.py so hidden Telegram-post localizations
still work in the bot (DB search + bot sync), and link to their Telegram post.

Idempotent. Prints BOTPATCH {json}. The API container must then be restarted.
"""
import json, os, py_compile, sys

PATH = "/app/app/services/rit_bot.py"
MARKER = "bot_only_tg_post"

OLD_FILTER = """    return (db.query(DownloadListing)
              .filter(DownloadListing.status == PUBLIC_STATUS,
                      DownloadListing.kind == LOCALIZATION_KIND)"""
NEW_FILTER = """    from sqlalchemy import and_, or_
    return (db.query(DownloadListing)
              .filter(or_(DownloadListing.status == PUBLIC_STATUS,
                          and_(DownloadListing.status == "unpublished",
                               DownloadListing.moderation_note.like("bot_only_tg_post%"))),
                      DownloadListing.kind == LOCALIZATION_KIND)"""

OLD_URL = '''def listing_url(row) -> str:
    preset = str(getattr(row, "url", "") or "").strip()'''
NEW_URL = '''def listing_url(row) -> str:
    if str(getattr(row, "moderation_note", "") or "").startswith("bot_only_tg_post"):
        try:
            for part in (getattr(row, "download_parts", None) or []):
                u = str((part or {}).get("url") if isinstance(part, dict) else part or "")
                tail = u.rstrip("/").split("/")[-1]
                if "t.me/" in u and tail.isdigit():
                    return u
        except Exception:
            pass
        src = str(getattr(row, "source_site_url", "") or "")
        if "t.me/" in src:
            return src
    preset = str(getattr(row, "url", "") or "").strip()'''


def main():
    out = {"path": PATH, "changed": False, "already": False}
    try:
        src = open(PATH, "r", encoding="utf-8").read()
    except Exception as e:
        out["error"] = "read: " + str(e)[:160]
        print("BOTPATCH " + json.dumps(out), flush=True)
        return
    if MARKER in src and "bot_only_tg_post%" in src:
        out["already"] = True
        print("BOTPATCH " + json.dumps(out), flush=True)
        return
    new = src
    if OLD_FILTER in new:
        new = new.replace(OLD_FILTER, NEW_FILTER, 1)
    else:
        out["filter_missing"] = True
    if OLD_URL in new:
        new = new.replace(OLD_URL, NEW_URL, 1)
    else:
        out["url_missing"] = True
    if new == src:
        out["error"] = "no patch applied"
        print("BOTPATCH " + json.dumps(out), flush=True)
        return
    open(PATH, "w", encoding="utf-8").write(new)
    try:
        py_compile.compile(PATH, doraise=True)
    except Exception as e:
        open(PATH, "w", encoding="utf-8").write(src)
        out["error"] = "compile: " + str(e)[:200]
        print("BOTPATCH " + json.dumps(out), flush=True)
        return
    out["changed"] = True
    out["bytes"] = len(new)
    print("BOTPATCH " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
