#!/usr/bin/env python3
"""Run the Steam popularity sync once (release 79), for cron.

Usage (inside the API container or venv):
    python -m scripts.steam_sync
    python scripts/steam_sync.py --no-match

Reads the same public Steam lists as ``POST /api/admin/steam/sync``, updates
``steam_rank``/``steam_synced_at`` on listings, fills missing App IDs from source links
and stores a ``steam_sync_runs`` row with the counts and source errors. Prints a short
summary and exits 0 when at least one source loaded, 1 when every source failed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402
from app.services import steam_sync  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Steam popularity lists into Ritro")
    parser.add_argument("--no-match", action="store_true", help="skip title matching")
    parser.add_argument("--match-limit", type=int, default=steam_sync.MATCH_LIMIT_PER_RUN)
    args = parser.parse_args()

    with SessionLocal() as db:
        payload = steam_sync.sync_once(
            db, do_match=not args.no_match, match_limit=max(0, int(args.match_limit)))
    counts = payload.get("counts") or {}
    print(json.dumps({
        "run_id": payload.get("run_id"),
        "counts": counts,
        "errors": payload.get("errors") or [],
    }, ensure_ascii=False, indent=2))
    return 0 if int(counts.get("sources_ok") or 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
