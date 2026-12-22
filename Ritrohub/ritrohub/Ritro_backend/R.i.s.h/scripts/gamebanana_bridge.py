#!/usr/bin/env python3
"""GameBanana bridge runner (release 54).

The owner's own way to run the bridge is the tick inside the Windows client, which calls
``app.services.gb_pipeline.run_once(config, on_progress)``. This small script is the same
pipeline for a server, a cron job or a Windows Task Scheduler entry (every 3 days):
standard library only, every action logged in Persian.

    python3 scripts/gamebanana_bridge.py --site-url https://ritrohub.ir \\
        --api-token "$RITRO_API_TOKEN" --dest user@server:/var/www/dl/mods \\
        --public-url-base https://dl.ritrohub.ir/mods --game Deadlock --limit 5

Args mirror the config keys of ``run_once``; ``--dry-run`` downloads/posts nothing and
``--auto-publish`` (off by default) publishes directly instead of leaving drafts.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
BACKEND_ROOT = HERE.parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import gb_pipeline  # noqa: E402


def build_config(args) -> dict:
    return {
        "site_url": args.site_url or os.getenv("RITRO_SITE_URL", ""),
        "api_token": args.api_token or os.getenv("RITRO_API_TOKEN", ""),
        "games": list(args.game or []),
        "min_downloads": args.min_downloads,
        "max_mb": args.max_mb,
        "limit": args.limit,
        "per_game_max": args.per_game_max,
        "delay": args.delay,
        "dest": args.dest or "",
        "public_url_base": args.public_url_base or "",
        "no_upload": bool(args.no_upload),
        "dry_run": bool(args.dry_run),
        "auto_publish": bool(args.auto_publish),
        "every_days": 0 if args.force else args.every_days,
        "force": bool(args.force),
        "state_path": args.state or "",
        "download_dir": args.download_dir or "",
        "include_launchers": not args.no_launchers,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="پل گیم‌بانانا → ریترو (همان pipeline که دکمهٔ برنامهٔ ویندوز اجرا می‌کند)")
    parser.add_argument("--game", action="append", default=[], metavar="NAME_OR_ID",
                        help="نام یا شناسهٔ گیم‌بانانای بازی؛ تکرارپذیر. خالی = همهٔ بازی‌های سایت")
    parser.add_argument("--min-downloads", type=int, default=1000)
    parser.add_argument("--max-mb", type=float, default=120)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--per-game-max", type=int, default=3)
    parser.add_argument("--delay", type=float, default=3.0, help="ثانیه بین هر ماد (پیش‌فرض ۳)")
    parser.add_argument("--site-url", default="")
    parser.add_argument("--api-token", default="", help="یا متغیر محیطی RITRO_API_TOKEN")
    parser.add_argument("--dest", default="", help="مقصد rsync/scp مثل user@host:/path")
    parser.add_argument("--public-url-base", default="", help="آدرس عمومی پوشهٔ فایل‌ها")
    parser.add_argument("--no-upload", action="store_true", help="فقط لینک خود گیم‌بانانا ثبت شود")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--auto-publish", action="store_true",
                        help="پیش‌فرض خاموش: پیش‌نویس در /admin/drafts می‌ماند")
    parser.add_argument("--every-days", type=int, default=3)
    parser.add_argument("--force", action="store_true", help="فارغ از فاصلهٔ ۳ روزه اجرا کن")
    parser.add_argument("--state", default="", help="مسیر فایل state")
    parser.add_argument("--download-dir", default="", help="پوشهٔ دانلود موقت")
    parser.add_argument("--no-launchers", action="store_true")
    args = parser.parse_args(argv)

    def on_progress(step: str, message: str) -> None:
        print(f"[{gb_pipeline.STEP_LABELS_FA.get(step, step)}] {message}", flush=True)

    try:
        summary = gb_pipeline.run_once(build_config(args), on_progress)
    except gb_pipeline.PipelineError as error:
        print(f"خطا: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("لغو شد.", file=sys.stderr)
        return 130
    if summary.get("skipped"):
        return 0
    print(
        "خلاصه: {} مورد ({} تازه، {} به‌روزرسانی، {} خطا{})".format(
            summary.get("total", 0), summary.get("created", 0), summary.get("updated", 0),
            summary.get("failed", 0),
            f"، {summary.get('published', 0)} منتشر" if summary.get("published") else ""),
        flush=True,
    )
    for line in summary.get("messages", []):
        print(f"  - {line}", flush=True)
    return 0 if not summary.get("failed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
