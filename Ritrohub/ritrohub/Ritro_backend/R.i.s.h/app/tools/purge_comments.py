"""Remove the comments whose two weeks ran out with no star at all (R1-lite21).

The owner removed the auto-delete rule on 18 December 2026. While AUTO_PURGE_ENABLED is
False (app/services/comment_lifecycle.py) this command is a safe no-op: it deletes nothing
and prints a total of zero, so an old cron/systemd timer cannot remove any comment.

The API already sweeps opportunistically, at most once an hour, whenever a listing's
comments are read. This command is the same rule run from the outside — from cron or a
systemd timer — so a quiet site still gets its housekeeping, and the log of what went is
kept where an operator can read it:

    python -m app.tools.purge_comments            # do it
    python -m app.tools.purge_comments --dry-run  # only list what would go

Exempt, as the owner asked: staff comments, a comment an admin kept («نگه‌دار») or pinned,
any comment that has a reply, and comments on listings younger than two weeks.

The exit code is 0 on success; the report is printed as one line per comment and a total,
so a timer's journal shows exactly what the run did.
"""
from __future__ import annotations

import argparse
import sys

from app.db.session import SessionLocal
from app.services import comment_lifecycle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="حذف خودکار نظرها (خاموش است؛ چیزی پاک نمی‌شود)")
    parser.add_argument("--dry-run", action="store_true",
                        help="فقط نشان بده چه چیزی حذف می‌شود؛ چیزی پاک نشود")
    parser.add_argument("--json", action="store_true", help="خروجی JSON برای اتوماسیون")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        report = comment_lifecycle.purge(db, dry_run=args.dry_run)
    finally:
        db.close()

    if args.json:
        import json
        print(json.dumps(report, ensure_ascii=False))
        return 0

    verb = "would be removed" if args.dry_run else "removed"
    for item in report["items"]:
        print(f"#{item['id']} on listing {item['listing_id']} "
              f"(author {item['author_id']}, stars {item['star_count']}, "
              f"expired {item['expired_at']}) {verb}")
    print(f"total {verb}: {len(report['items'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
