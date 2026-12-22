#!/usr/bin/env python3
"""Release 92 — mirror every external image the site still shows onto this server as WebP.

Run inside the API container (same environment as the app, so Pillow and the database
settings are the ones the site uses):

    docker exec ritro1-api-1 python scripts/mirror_external_images.py

or from the backend folder on the host with the app's Python:

    python scripts/mirror_external_images.py

What it does:
Release 106: by default this script mirrors ONLY each listing's main cover
(download_listings.images[0]); gallery images, logos, avatars and backgrounds keep
their remote URLs unless RIT_MIRROR_IMAGES=1 is set in the environment (then it
mirrors every image again as described below).

It scans download_listings.images (cover first, then gallery), source_site_logo,
  companies[].logo, pro_appearance.background_image;
* companies.logo and source_sites.logo (site and client logos);
* site_content_versions.content: brand.logo, trust_badge_image,
  appearance.background_image and ads[].image_url;
* content_submissions.images;
* users: profile_appearance.avatar / .banner and the linked Steam, Google and GitHub
  avatar URLs;
* upload_groups.profile_appearance.logo / .banner;
* every value that is a full http(s) URL is downloaded once (8 s timeout, 8 MB cap,
  Pillow type check), converted to WebP (quality 82, animated GIF stays GIF) and stored
  under FRONTEND_DIR/data/uploads/mirrored/<sha256>.<ext>; the DB field is rewritten to
  the local /data/uploads/mirrored/ path;
* a failed download (network error, too big, not an image) keeps the original URL and is
  counted as failed, so a run never breaks the page;
* safe to run twice: local paths are skipped, the second run mirrors 0.

Prints one JSON line with the counts and exits non-zero only on a real failure.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Make ``app`` importable when this file is run as ``python scripts/mirror_external_images.py``
# from the backend folder or /app inside the container.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402
from app.services.image_mirror import mirror_external_images  # noqa: E402


def main() -> int:
    db = SessionLocal()
    try:
        stats = mirror_external_images(db)
    finally:
        db.close()
    print(json.dumps({"ok": True, **stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
