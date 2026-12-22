"""Send due Telegram channel posts from the outbox (R1-final3).

The API flushes a few rows opportunistically after each admin action, but a quiet site (or
a Telegram outage that outlasted a request) needs a worker outside the request too:

    python -m app.tools.telegram_post --once       # send what is due now, then exit
    python -m app.tools.telegram_post --dry-run    # show due rows without sending
    python -m app.tools.telegram_post              # loop every 60 seconds

Retry backoff is 1m, 5m, 30m, 2h; after five attempts the row is marked failed and stays
visible in the owner panel. The token is read from the database and never printed.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from app.db.session import SessionLocal
from app.services import telegram_channel


def _run_once(dry_run: bool = False, limit: int = telegram_channel.DEFAULT_LIMIT) -> dict:
    with SessionLocal() as db:
        report = telegram_channel.flush_outbox(db, limit=limit, dry_run=dry_run)
        if not dry_run:
            db.commit()
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ارسال پست‌های در نوبت کانال تلگرام")
    parser.add_argument("--once", action="store_true", help="یک بار اجرا و خروج")
    parser.add_argument("--dry-run", action="store_true",
                        help="فقط نشان بده چه چیزی در نوبت است؛ چیزی نفرست")
    parser.add_argument("--json", action="store_true", help="خروجی JSON")
    parser.add_argument("--limit", type=int, default=telegram_channel.DEFAULT_LIMIT)
    args = parser.parse_args(argv)

    def report_once(dry_run: bool) -> dict:
        report = _run_once(dry_run=dry_run, limit=max(1, min(int(args.limit or 5), 50)))
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        elif report.get("dry_run"):
            for item in report.get("items", []):
                print(f"#{item['id']} [{item['kind']}] listing {item['listing_id']} "
                      f"attempts={item['attempts']}\n{item.get('payload', '')}\n")
            print(f"due: {report.get('due', 0)}")
        elif "skipped" in report:
            print(f"skipped: {report['skipped']} (due {report.get('due', 0)})")
        else:
            for item in report.get("items", []):
                state = "sent" if item.get("ok") else (item.get("status") or "retry")
                line = f"#{item['id']} {state}"
                if item.get("error"):
                    line += f": {item['error']}"
                print(line)
            print(f"due {report.get('due', 0)}: sent {report.get('sent', 0)}, "
                  f"retry {report.get('retried', 0)}, failed {report.get('failed', 0)}")
        return report

    if args.dry_run or args.once:
        report_once(args.dry_run)
        return 0
    try:
        while True:
            report_once(False)
            time.sleep(60)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
