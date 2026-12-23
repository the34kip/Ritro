"""Idempotent patch for ops/weekly_crawler.py, run before a crawl pass.

Phase 6 (new games from Steam popular) changes:
  * Persian text: an English Steam summary is translated with
    app.services.translate.translate_to_persian instead of being stored in English.
  * ARGS["publish_games"] (default false) creates new drafts as approved, not pending.
Safe to run twice; exits 0 when already applied.
"""
import io
import os

TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weekly_crawler.py")
MARK = "PATCH-GAMES-V2"

OLD_DESC = '                        desc = (page.get("description") or lk.get("summary") or lk.get("description") or "").strip()\n                        if len(desc) < 40:\n                            desc = f"{title} — دانلود از {match.get(\'site_name\')}."\n'
NEW_DESC = '                        desc = (page.get("description") or "").strip()\n                        if len(desc) < 40:\n                            desc = _persian_text((lk.get("summary") or lk.get("description") or "").strip(), ginfo)\n                        if len(desc) < 40:\n                            desc = f"{title} — دانلود از {match.get(\'site_name\')}."  # PATCH-GAMES-V2\n'

OLD_ST = 'draft = dl_api._create_listing(db, None, actor, clean, status="pending", sources=[src_row])'
NEW_ST = '_status = "approved" if (ARGS.get("publish_games") and not DRY) else "pending"\n                            draft = dl_api._create_listing(db, None, actor, clean, status=_status, sources=[src_row])  # PATCH-GAMES-V2'

HELPER = '''

def _persian_text(text, info=None):
    """English Steam text -> Persian; falls back to the input when translation fails."""
    value = " ".join(str(text or "").split())
    if not value:
        return ""
    latin = sum(1 for ch in value if "a" <= ch.lower() <= "z")
    persian = sum(1 for ch in value if "\u0600" <= ch <= "\u06ff")
    if persian >= max(20, latin // 4):
        return value
    try:
        from app.services import translate as tr
        out = " ".join((tr.translate_to_persian(value) or "").split())
        if out:
            if isinstance(info, dict):
                info["translated"] = int(info.get("translated") or 0) + 1
            return out
    except Exception as exc:
        if isinstance(info, dict):
            info.setdefault("translate_errors", []).append(type(exc).__name__)
    return value

'''


def main():
    if not os.path.isfile(TARGET):
        print("patch_weekly_games: target missing")
        return 1
    src = io.open(TARGET, encoding="utf-8").read()
    if MARK in src and "_persian_text(" in src:
        print("patch_weekly_games: already applied")
        return 0
    out = src
    if MARK not in out:
        if OLD_DESC not in out:
            print("patch_weekly_games: description block not found")
            return 2
        out = out.replace(OLD_DESC, NEW_DESC, 1)
    if OLD_ST in out:
        out = out.replace(OLD_ST, NEW_ST, 1)
    elif "_status = \"approved\" if (ARGS.get(\"publish_games\")" not in out:
        print("patch_weekly_games: status line not found")
        return 3
    if "_persian_text(" not in out.split("def main()")[0]:
        if "\n\ndef main():\n" not in out:
            print("patch_weekly_games: main() anchor not found")
            return 4
        out = out.replace("\n\ndef main():\n", HELPER + "\ndef main():\n", 1)
    io.open(TARGET, "w", encoding="utf-8").write(out)
    print("patch_weekly_games: applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
