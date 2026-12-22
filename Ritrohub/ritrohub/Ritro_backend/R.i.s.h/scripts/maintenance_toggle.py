#!/usr/bin/env python3
"""Toggle RitroHub maintenance mode from the server shell (release 118).

Usage (inside the API container):
    python scripts/maintenance_toggle.py status
    python scripts/maintenance_toggle.py on
    python scripts/maintenance_toggle.py off

The state lives in app_settings["maintenance_mode"] and is read by the API gate and the
SvelteKit front-end gate on the next request (no restart needed). MAINTENANCE_MODE=on|off
in the API container's environment overrides the database row.
"""
from __future__ import annotations

import json
import sys

from app.db.session import SessionLocal
from app.models import User
from app.services import maintenance as service


def _actor(db):
    for role in ("owner", "admin"):
        user = db.query(User).filter(User.role == role, User.is_active.is_(True)).order_by(User.id.asc()).first()
        if user is not None:
            return user
    return None


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    json_out = "--json" in argv
    action = (args[0] if args else "status").strip().lower()
    with SessionLocal() as db:
        if action in {"status", "show"}:
            enabled = service.is_enabled(db)
            data = {"enabled": enabled, "state": "on" if enabled else "off",
                    "db_state": service.db_state(db), "env": service.env_state() or "auto",
                    "bypass_key": service.bypass_key(), "bypass_query": service.BYPASS_QUERY,
                    "bypass_cookie": service.BYPASS_COOKIE}
        else:
            parsed = service.parse_state(action)
            if parsed is None:
                print("usage: maintenance_toggle.py status|on|off [--json]", file=sys.stderr)
                return 2
            data = service.set_enabled(db, parsed, actor=_actor(db))
            data.update({"db_state": service.db_state(db), "bypass_key": service.bypass_key(),
                         "bypass_query": service.BYPASS_QUERY, "bypass_cookie": service.BYPASS_COOKIE})
    if json_out:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"maintenance: {data['state']} (db={data.get('db_state')}, env={data.get('env')})")
        print(f"bypass: /?{data['bypass_query']}={data['bypass_key']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
