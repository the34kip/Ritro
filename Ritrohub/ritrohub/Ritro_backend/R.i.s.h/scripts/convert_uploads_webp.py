#!/usr/bin/env python3
"""Release 49 — convert every uploaded png/jpg under data/uploads to WebP.

Run inside the API container (the same environment as the app, so Pillow and the database
settings are the ones the site uses):

    docker compose --env-file Ritro_backend/R.i.s.h/.env \
        -f Ritro_backend/R.i.s.h/docker-compose.yml exec api \
        python scripts/convert_uploads_webp.py

or from the backend folder on the host with the app's Python:

    python scripts/convert_uploads_webp.py

What it does, exactly like POST /api/admin/media/webp-all:
* walks FRONTEND_DIR/data/uploads/{listings,brand,gallery,mirrored,bg};
* converts every .png/.jpg/.jpeg to a .webp next to it (Pillow, quality 82, method 6,
  alpha kept) and leaves the original in place so old links stay valid;
* rewrites database references (listing images, company/source logos, submission images,
  site-content brand logo, background image and trust badge) from the old .png/.jpg path
  to the new .webp path;
* prints one JSON line with the counts and exits non-zero only on a real failure.

Safe to run more than once: already-converted files are skipped and the originals remain.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Make ``app`` importable when this file is run as ``python scripts/convert_uploads_webp.py``
# from the backend folder or /app inside the container.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402
from app.services.webp_media import convert_uploads_and_rewrite_db  # noqa: E402


def main() -> int:
    db = SessionLocal()
    try:
        stats = convert_uploads_and_rewrite_db(db)
    finally:
        db.close()
    stats.pop("mapping", None)
    print(json.dumps({"ok": True, **stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
