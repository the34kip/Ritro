"""Run the ریت bot as its own process (release 53).

`app.main` already starts the poller in one background thread when the token is set, which
is what the ordinary deploy uses. This entry point is for the host that would rather keep
the bot out of the API process (a systemd unit, a second container, a manual run while
testing):

    python -m app.tools.run_rit_bot              # poll until Ctrl-C
    python -m app.tools.run_rit_bot --once       # one getUpdates round, then exit
    python -m app.tools.run_rit_bot --check      # getMe + register the commands, then exit
    python -m app.tools.run_rit_bot --refresh-archive --archive-query "gta 6"
    python -m app.tools.run_rit_bot --sync          # one sync round-trip with the site server

Syncing (release 103) is for the bot host outside Iran: set RIT_SYNC_URL (the full
endpoint, e.g. https://ritrohub.ir/api/bot/sync) and RIT_SYNC_KEY (the key from the owner
panel → «همگام‌سازی ربات») in .env; the poll loop then syncs every RIT_SYNC_INTERVAL
seconds (default 300). The same loop indexes the Telegram library, the archive index and
the synced listings; no database is needed on that host.

Telegram refuses two pollers of the same token (HTTP 409), so run one: this process or the
API thread, never both. The token is read from RIT_BOT_TOKEN (or RIT_TELEGRAM_TOKEN) and is
never printed; `--check` shows the bot's @username and the commands it registered.
"""
from __future__ import annotations

import argparse
import json
import sys

from app.services import rit_bot


def _check() -> int:
    token, source = rit_bot.resolve_token()
    if not token:
        print("توکن نیست: RIT_BOT_TOKEN یا RIT_TELEGRAM_TOKEN را روی سرور تنظیم کن یا توکن را در پنل مالک ذخیره کن.")
        return 2
    api = rit_bot.BotAPI(token, proxy=rit_bot.resolve_proxy())
    me = api.call("getMe", {}, timeout=15)
    if not me.get("ok"):
        print(f"getMe ناموفق: {me.get('error')}")
        return 1
    account = me.get("result") or {}
    print(f"bot: @{account.get('username')} ({account.get('first_name')})")
    report = rit_bot.register_commands(api)
    for method, ok in report["steps"].items():
        print(f"{method}: {'ok' if ok else 'failed'}")
    print(f"enabled: {'yes' if rit_bot.bot_enabled() else 'no'} (token: {source})")
    webhook = rit_bot.delete_webhook(api)
    print(f"deleteWebhook: {'ok' if webhook else 'failed'}")
    return 0 if report["ok"] else 1


def _once() -> int:
    token, _source = rit_bot.resolve_token()
    if not token:
        print("توکن نیست: RIT_BOT_TOKEN یا RIT_TELEGRAM_TOKEN را روی سرور تنظیم کن یا توکن را در پنل مالک ذخیره کن.")
        return 2
    api = rit_bot.BotAPI(token, proxy=rit_bot.resolve_proxy())
    outcome = api.call("getUpdates", {"timeout": 0, "allowed_updates": json.dumps(["message"])},
                       timeout=20)
    if not outcome.get("ok"):
        print(f"getUpdates ناموفق: {outcome.get('error')}")
        return 1
    updates = outcome.get("result") or []
    print(f"updates: {len(updates)}")
    for update in updates:
        record = rit_bot._process_update(update, api)  # noqa: SLF001 - the CLI is the same module family
        print(json.dumps(record, ensure_ascii=False))
    return 0


def _archive(query: str, limit: int) -> int:
    found = rit_bot.search_archive(query, limit=max(1, min(int(limit or 5), 20)))
    if found.get("error"):
        print(f"archive: {found['error']}")
    if not found["posts"]:
        print("چیزی پیدا نشد.")
        return 0
    for post in found["posts"]:
        print(f"• {post['game']} — {post['url']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ربات ریت (Ritro_peak_bot)")
    parser.add_argument("--once", action="store_true", help="یک دور getUpdates و خروج")
    parser.add_argument("--check", action="store_true", help="getMe و ثبت دستورها")
    parser.add_argument("--refresh-archive", action="store_true",
                        help="کش و ایندکس آرشیو را پاک کن، کانال‌ها را دوباره بخوان و نتیجه را نشان بده")
    parser.add_argument("--archive-query", default="", help="با --refresh-archive: عبارت جست‌وجو")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args(argv)
    if args.check:
        return _check()
    if args.once:
        return _once()
    if args.sync:
        report = rit_bot.sync_with_site()
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report.get("ok") else 1
    if args.refresh_archive:
        from app.services import archive_search
        archive_search.reset_cache()
        archive_search.reset_index()
        return _archive(args.archive_query, args.limit)
    rit_bot.clear_stop()
    try:
        rit_bot.run_poll_loop()
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
