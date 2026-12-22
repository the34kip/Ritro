#!/usr/bin/env python3
"""Bulk import a Par30Games extraction JSON file as pending draft listings (release 111).

Usage (inside the API container or venv):
    python scripts/import_par30_json.py inbox/2026-12-21/final_test_results.json --dry-run
    python scripts/import_par30_json.py path/to/extraction.json --limit 10
    python scripts/import_par30_json.py path/to/extraction.json --update

The JSON is the extraction format: a list (or an object with an ``items`` / ``records``
list) of records with ``name``, ``url``, ``description``, ``minimum_requirements``,
``recommended_requirements``, ``metadata``, ``main_image``, ``gallery_images``, ``movies``,
``download_links`` and ``steam_appid`` (also accepted inside ``metadata``). Every new
record becomes a pending draft ``DownloadListing`` with Par30Games as its source and the
Windows client; an existing listing with the same Steam App ID, source URL or title is
skipped, unless ``--update`` refreshes its mapped content fields instead.

``--dry-run`` reads the database only to detect duplicates and reports the counts without
writing anything. Prints the summary JSON and exits 0 unless the file could not be read.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.api import steam_crawler as crawler_api  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services import par30_json_import as svc  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Import a Par30Games extraction JSON as Ritro draft listings")
    parser.add_argument("path", help="path to the extraction JSON file")
    parser.add_argument("--limit", type=int, default=0,
                        help="import at most this many records (0 = all)")
    parser.add_argument("--dry-run", action="store_true",
                        help="only report what would be created/updated/skipped")
    parser.add_argument("--update", action="store_true",
                        help="refresh existing listings that match a record instead of skipping")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        records = svc.load_records(Path(args.path))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    limit = args.limit if args.limit and args.limit > 0 else None
    with SessionLocal() as db:
        actor = crawler_api._resolve_actor(db, None)
        if actor is None and not args.dry_run:
            print(json.dumps({"error": "حساب مدیر فعال پیدا نشد."}, ensure_ascii=False))
            return 1
        summary = svc.run_import(
            db, actor, records, dry_run=bool(args.dry_run), update=bool(args.update),
            limit=limit,
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
