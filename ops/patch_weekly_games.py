"""Idempotent patch for ops/weekly_crawler.py (run on the Actions runner before shipping it).

What it changes, honestly and only for phase 6 (new games from Steam popular):
  1. Persian text: when the matched Iranian post has no usable Persian description, the
     English Steam summary is translated with app.services.translate.translate_to_persian
     instead of being stored in English. Technical words stay English (that service does it).
  2. Publish switch: ARGS["publish_games"] (default false) decides whether new drafts are
     created as "pending" (admin approval) or straight "approved" (verified live link only).
  3. Per-game progress lines on stdout (GAMES_START / GAME_SKIP / GAME_WOULD / GAME_CREATED /
     GAME_FAIL) so a detached crawl reports as it goes.

Run: python3 ops/patch_weekly_games.py   (safe to run twice)
"""
from __future__ import annotations

import io
import os
import sys

TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_crawler.py")
MARK = "# PATCH-GAMES-V2"
MARK_PROG = "# PATCH-PROGRESS-1"

OLD_DESC = '''                        desc = (page.get("description") or lk.get("summary") or lk.get("description") or "").strip()
                        if len(desc) < 40:
                            desc = f"{title} — دانلود از {match.get('site_name')}."
'''

NEW_DESC = '''                        desc = (page.get("description") or "").strip()
                        if len(desc) < 40:
                            steam_text = (lk.get("summary") or lk.get("description") or "").strip()
                            desc = _persian_text(steam_text, ginfo)
                        if len(desc) < 40:
                            desc = f"{title} — دانلود از {match.get('site_name')}."  # PATCH-GAMES-V2
'''

OLD_STATUS = '''                            draft = dl_api._create_listing(db, None, actor, clean, status="pending", sources=[src_row])'''
NEW_STATUS = '''                            _status = "approved" if (ARGS.get("publish_games") and not DRY) else "pending"
                            draft = dl_api._create_listing(db, None, actor, clean, status=_status, sources=[src_row])  # PATCH-GAMES-V2'''

HELPER = '''

def _persian_text(text, info=None):
    """English Steam text -> Persian via the backend translator; falls back to the input.

    Never raises: a translation failure keeps the English text so the draft is still made.
    """
    value = " ".join(str(text or "").split())
    if not value:
        return ""
    latin = sum(1 for ch in value if "a" <= ch.lower() <= "z")
    persian = sum(1 for ch in value if "\\u0600" <= ch <= "\\u06ff")
    if persian >= max(20, latin // 4):
        return value
    try:
        from app.services import translate as _tr
        out = _tr.translate_to_persian(value) or ""
        out = " ".join(out.split())
        if out:
            if isinstance(info, dict):
                info["translated"] = int(info.get("translated") or 0) + 1
            return out
    except Exception as exc:
        if isinstance(info, dict):
            info.setdefault("translate_errors", []).append(type(exc).__name__)
    return value

'''


PROG = [
    ('                ginfo["appids"] = len(appids)\n',
     '                ginfo["appids"] = len(appids)\n                print("GAMES_START appids=%d" % len(appids), flush=True)  # PATCH-PROGRESS-1\n'),
    ('                        if not match or not match.get("url"):\n                            ginfo["no_match"] += 1\n',
     '                        if not match or not match.get("url"):\n                            ginfo["no_match"] += 1\n                            print("GAME_SKIP %s %s no_match" % (appid, title[:60]), flush=True)  # PATCH-PROGRESS-1\n'),
    ('                        if not parts:\n                            ginfo["no_live_download"] += 1\n',
     '                        if not parts:\n                            ginfo["no_live_download"] += 1\n                            print("GAME_SKIP %s %s no_live_download" % (appid, title[:60]), flush=True)  # PATCH-PROGRESS-1\n'),
    ('                            ginfo["would_create"].append({"appid": appid, "title": title[:70], "site": match.get("site_name"), "parts": len(clean_parts), "score": match.get("score")})\n',
     '                            ginfo["would_create"].append({"appid": appid, "title": title[:70], "site": match.get("site_name"), "parts": len(clean_parts), "score": match.get("score")})\n                            print("GAME_WOULD %s %s parts=%d" % (appid, title[:60], len(clean_parts)), flush=True)  # PATCH-PROGRESS-1\n'),
    ('                            ginfo["created"].append({"id": draft.id, "appid": appid, "title": draft.title[:70], "site": match.get("site_name"), "parts": len(clean_parts)})\n',
     '                            ginfo["created"].append({"id": draft.id, "appid": appid, "title": draft.title[:70], "site": match.get("site_name"), "parts": len(clean_parts)})\n                            print("GAME_CREATED id=%s appid=%s title=%s parts=%d" % (draft.id, appid, title[:60], len(clean_parts)), flush=True)  # PATCH-PROGRESS-1\n'),
    ('                        ginfo["failed"] += 1\n                        out["errors"].append(f"game {appid}: {type(e).__name__}")',
     '                        ginfo["failed"] += 1\n                        print("GAME_FAIL %s %s" % (appid, type(e).__name__), flush=True)  # PATCH-PROGRESS-1\n                        out["errors"].append(f"game {appid}: {type(e).__name__}")'),
]


def _apply_progress(out: str):
    if MARK_PROG in out:
        return out, True
    missing = []
    for old, new in PROG:
        if old in out:
            out = out.replace(old, new, 1)
        else:
            missing.append(old.splitlines()[0].strip()[:60])
    return out, not missing


def main() -> int:
    if not os.path.isfile(TARGET):
        print("patch_weekly_games: target missing", TARGET, file=sys.stderr)
        return 1
    src = io.open(TARGET, encoding="utf-8").read()
    if MARK in src and "_persian_text" in src and MARK_PROG in src:
        print("patch_weekly_games: already applied")
        return 0
    out = src
    if OLD_DESC in out:
        out = out.replace(OLD_DESC, NEW_DESC, 1)
    elif "PATCH-GAMES-V2" not in out:
        print("patch_weekly_games: description block not found", file=sys.stderr)
        return 2
    if OLD_STATUS in out:
        out = out.replace(OLD_STATUS, NEW_STATUS, 1)
    elif "_status = \"approved\" if (ARGS.get(\"publish_games\")" not in out:
        print("patch_weekly_games: status line not found", file=sys.stderr)
        return 3
    if "_persian_text(" not in out.split("def main()")[0]:
        anchor = "\n\ndef main():\n"
        if anchor not in out:
            print("patch_weekly_games: main() anchor not found", file=sys.stderr)
            return 4
        out = out.replace(anchor, HELPER + "\ndef main():\n", 1)
    out, prog_ok = _apply_progress(out)
    if not prog_ok:
        print("patch_weekly_games: some progress anchors missing (continuing)", file=sys.stderr)
    io.open(TARGET, "w", encoding="utf-8").write(out)
    print("patch_weekly_games: applied prog=%s" % prog_ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
