"""Weekly GitHub backup worker (RitroHub-1.0-release3).

Run from the backend folder (where ``.env`` and ``app/`` live):

    python -m app.tools.backup_github            # export + upload now
    python -m app.tools.backup_github --dry-run  # export to a temp folder, print the report
    python -m app.tools.backup_github --json     # machine-readable report

The settings (repo, branch, write-only GitHub token, day/time, retention) live in the
owner panel at ``/admin/owner`` → «بکاپ در گیت‌هاب» and are stored in ``app_settings``.
The token is read from the database and never printed.
"""
from __future__ import annotations

import argparse
import json
import sys

from app.db.session import SessionLocal
from app.services import github_backup


def _run(dry_run: bool = False) -> dict:
    with SessionLocal() as db:
        return github_backup.run_backup(db, dry_run=dry_run, trigger="cli")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="بکاپ هفتگی داده‌های ریترو در گیت‌هاب")
    parser.add_argument("--dry-run", action="store_true",
                        help="فقط خروجی را بساز و گزارش بده؛ چیزی روی گیت‌هاب نمی‌نویسد")
    parser.add_argument("--json", action="store_true", help="خروجی JSON")
    args = parser.parse_args(argv)

    try:
        report = _run(dry_run=args.dry_run)
    except Exception as exc:
        report = {"ok": False, "status": "failed",
                  "message": github_backup._safe(f"اجرای بکاپ خطا داد: {exc}")}

    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        print(report.get("message") or ("موفق" if report.get("ok") else "ناموفق"))
        if report.get("summary"):
            for table, count in report["summary"].items():
                print(f"  {table}: {count}")
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
