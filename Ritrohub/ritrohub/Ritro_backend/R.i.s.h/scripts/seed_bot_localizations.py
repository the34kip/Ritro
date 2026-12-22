"""Seed ``bot_localizations`` from a JSON file (release 74).

The ریت bot keeps the فارسی‌ساز files it hands out in Telegram in the ``bot_localizations``
table: game, aliases, the Telegram document ``file_id``, an optional caption and the link
back to the chat/post the file came from. Nothing is uploaded: the bot only sends the
``file_id`` (or a listing's own download link) into the chat that asked.

Run inside the API container:

    docker exec ritro1-api-1 python scripts/seed_bot_localizations.py data-bot-files.json
    docker exec ritro1-api-1 python scripts/seed_bot_localizations.py data-bot-files.json --dry-run

The JSON file is a list of objects (or {"items": [...]}):

    [{"game": "Deadlock", "title": "فارسی‌ساز Deadlock", "aliases": ["دلاک‌لاک"],
      "file_id": "BQACAgQAAx...", "caption": "…", "source_url": "https://t.me/…",
      "enabled": true}]

A row with the same game (compared case-insensitively with Persian ی/ک unified) is updated
instead of duplicated, so running the file again is safe. Rows given with ``"enabled":
false`` are kept as drafts. Without a file the script prints a short empty template.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import rit_bot  # noqa: E402

TEMPLATE = [
    {
        "game": "Deadlock",
        "title": "فارسی‌ساز Deadlock",
        "aliases": ["دلاک‌لاک", "deadlock persian"],
        "file_id": "PUT_THE_TELEGRAM_DOCUMENT_FILE_ID_HERE",
        "caption": "فارسی‌ساز Deadlock",
        "source_url": "https://t.me/Ritro_peak",
        "enabled": True,
    }
]


def _load(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("items") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise SystemExit("فایل باید یک لیست از ردیف‌ها باشد یا {\"items\": [...]}.")
    out: list[dict] = []
    for entry in items:
        if isinstance(entry, dict) and str(entry.get("game") or "").strip():
            out.append(entry)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="برداشت فارسی‌سازهای ربات از فایل JSON به جدول bot_localizations")
    parser.add_argument("file", nargs="?", default="", help="فایل JSON ورودی")
    parser.add_argument("--dry-run", action="store_true", help="فقط نشان بده چه چیزی نوشته می‌شود")
    args = parser.parse_args(argv)
    if not args.file:
        print(json.dumps(TEMPLATE, ensure_ascii=False, indent=2))
        return 0
    path = Path(args.file)
    if not path.exists():
        print(f"فایل پیدا نشد: {path}")
        return 2
    entries = _load(path)
    from app.db.session import SessionLocal
    from app.models import BotLocalization
    created = updated = skipped = 0
    with SessionLocal() as db:
        existing = db.query(BotLocalization).limit(5000).all()
        by_game = {rit_bot.normalize(row.game): row for row in existing if row.game}
        for entry in entries:
            game = str(entry.get("game") or "").strip()[:120]
            key = rit_bot.normalize(game)
            if not key:
                skipped += 1
                continue
            row = by_game.get(key)
            if row is None:
                row = BotLocalization(game=game)
                db.add(row)
                by_game[key] = row
                created += 1
            else:
                updated += 1
            row.game = game
            row.title = str(entry.get("title") or game).strip()[:160]
            row.aliases = [str(item).strip()[:80] for item in (entry.get("aliases") or []) if str(item).strip()][:20]
            row.file_id = str(entry.get("file_id") or "").strip()[:512]
            row.caption = str(entry.get("caption") or "").strip()[:1000]
            row.source_url = str(entry.get("source_url") or "").strip()[:1024]
            row.enabled = bool(entry.get("enabled", True))
        if args.dry_run:
            db.rollback()
            print(f"dry-run: {created} تازه، {updated} به‌روزرسانی، {skipped} رد شد")
            return 0
        db.commit()
    print(f"انجام شد: {created} تازه، {updated} به‌روزرسانی، {skipped} رد شد")
    return 0


if __name__ == "__main__":
    sys.exit(main())
