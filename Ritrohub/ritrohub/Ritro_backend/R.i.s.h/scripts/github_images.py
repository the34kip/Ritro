"""Sweep listing images into the public GitHub images repo (RitroHub 2026-12-22).

Run inside the API container:

    python scripts/github_images.py --sync            # rewrite DB (uploads local files if GITHUB_IMAGES_TOKEN is set)
    python scripts/github_images.py --sync --dry-run  # only report what would change
    python scripts/github_images.py --upload /data/uploads/listings/abc.webp   # upload one file, print its URL

Env: GITHUB_IMAGES_REPO (default the34kip/ritro-images), GITHUB_IMAGES_BRANCH (main),
GITHUB_IMAGES_BASE (default jsDelivr), GITHUB_IMAGES_TOKEN (contents:write; optional).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, "/app")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync", action="store_true", help="rewrite listing image URLs")
    parser.add_argument("--dry-run", action="store_true", help="report only")
    parser.add_argument("--upload", action="append", default=[], help="local upload path to push")
    parser.add_argument("--no-steam-covers", action="store_true", help="skip Steam cover mirroring")
    parser.add_argument("--json", action="store_true", default=True)
    args = parser.parse_args()

    from app.services import github_images

    out = {"repo": github_images.repo(), "base": github_images.base_url(),
           "has_token": bool(github_images.token())}
    if args.upload:
        out["uploaded"] = {path: github_images.upload_local_file(path) for path in args.upload}
    if args.sync:
        from app.db.session import SessionLocal
        db = SessionLocal()
        try:
            out["sync"] = github_images.sync_listings(
                db, dry_run=args.dry_run, upload=not args.dry_run,
                steam_covers=not args.no_steam_covers)
        finally:
            db.close()
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
