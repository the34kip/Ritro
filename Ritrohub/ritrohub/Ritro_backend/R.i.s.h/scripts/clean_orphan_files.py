#!/usr/bin/env python3
"""Release 101 — delete stored uploads and temp files no database record references.

Run inside the API container (same environment as the app, so the database settings are
the ones the site uses):

    docker compose --env-file Ritro_backend/R.i.s.h/.env \
        -f Ritro_backend/R.i.s.h/docker-compose.yml exec api \
        python scripts/clean_orphan_files.py --dry-run

or from the backend folder on the host with the app's Python:

    python scripts/clean_orphan_files.py --dry-run
    python scripts/clean_orphan_files.py --delete

What it does, exactly like POST /api/admin/media/orphans/cleanup:
* walks FRONTEND_DIR/data/uploads (listings, brand, gallery, mirrored, bg, profiles,
  groups, promos, ...) and FRONTEND_DIR/data/ads, plus the tmp folders
  (data/tmp, data/uploads/tmp, tmp);
* keeps every file whose /data/... path appears in any database record (listing images,
  logos, pro appearance, site content and ads, submissions, avatars, profile/group look);
* keeps any file younger than --min-age-hours (default 24h) untouched;
* --dry-run (the default) only reports; --delete removes the files and reports the bytes.

Prints one JSON line with the counts and exits non-zero only on a real failure.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402
from app.services.orphan_files import cleanup_orphan_files  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Delete orphan upload files (default: dry run).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", default=True,
                       help="only report what would be deleted (default)")
    group.add_argument("--delete", "--apply", dest="delete", action="store_true",
                       help="actually delete the orphan files")
    parser.add_argument("--min-age-hours", type=float, default=24.0,
                        help="only files older than this many hours (default 24)")
    args = parser.parse_args(argv)
    dry_run = not bool(args.delete)
    db = SessionLocal()
    try:
        stats = cleanup_orphan_files(db, dry_run=dry_run, min_age_hours=args.min_age_hours)
    finally:
        db.close()
    print(json.dumps({"ok": True, **stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
