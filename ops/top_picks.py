"""Release 114: refresh today's «بازی‌های ویژه» / top-picks selection on the site.

Runs inside the API container (the same way the other ops scripts do):

    docker exec -e OPS_ARG_B64="..." -w /app ritro1-api-1 python /tmp/ops_top_picks.py

The optional argument (base64 in OPS_ARG_B64, else argv[1]) is a Tehran day YYYY-MM-DD;
empty means today. The picked ids are stored in app_settings and printed as one JSON
line so the daily-top-picks workflow can verify the public feed right after.
"""
from __future__ import annotations

import base64
import json
import os
import sys

sys.path.insert(0, "/app")


def _arg() -> str:
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:  # noqa: BLE001
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def main() -> int:
    from app.db.session import SessionLocal
    from app.services import daily_top_picks

    day = _arg() or None
    db = SessionLocal()
    try:
        result = daily_top_picks.refresh(db, day=day)
    finally:
        db.close()
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
