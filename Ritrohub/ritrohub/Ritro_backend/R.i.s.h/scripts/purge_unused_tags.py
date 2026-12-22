#!/usr/bin/env python3
"""Delete tag registry rows that no listing carries any more.

Run inside the API container:

    docker exec ritro1-api-1 python scripts/purge_unused_tags.py

Safe to run more than once.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.services.tags import DEFAULT_TAG_GRACE_HOURS, purge_unused_tags  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete tag registry rows no listing carries.")
    parser.add_argument("--grace-hours", type=float, default=0.0,
                        help=f"keep tags created within this many hours (default 0; sweep uses {DEFAULT_TAG_GRACE_HOURS:g})")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        removed = purge_unused_tags(db, grace_hours=args.grace_hours)
        db.commit()
    finally:
        db.close()
    print(json.dumps({"removed": removed}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
