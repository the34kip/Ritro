"""Pure sqlite tests for the launcher license layer and quick sign-in session token.

No network required:
``python tests/test_launcher_licenses_pure.py``
"""
from __future__ import annotations

import hashlib
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException, Response  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.api import deps  # noqa: E402
from app.api import launcher_licenses as ll  # noqa: E402
from app.core.security import digest_token  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.models import DownloadListing, LauncherLicense, SessionToken, User  # noqa: E402


class _Client:
    host = "127.0.0.1"


class _Req:
    def __init__(self, cookies=None, headers=None):
        self.cookies = dict(cookies or {})
        self.headers = dict(headers or {})
        self.client = _Client()
        self.state = type("S", (), {})()


def _fresh_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    return engine, Session()


def _user(db, username):
    u = User(username=username, display_name=username, is_active=True)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _expect_http(fn, status):
    try:
        fn()
    except HTTPException as exc:
        assert exc.status_code == status, (exc.status_code, exc.detail)
        return exc
    raise AssertionError(f"expected HTTP {status}")


def test_activate_requires_auth():
    _, db = _fresh_db()
    req = _Req()
    _expect_http(lambda: deps.token_user(req, Response(), db), 401)
    req2 = _Req(headers={"authorization": "Bearer nope"})
    _expect_http(lambda: deps.token_user(req2, Response(), db), 401)


def test_activate_creates_license_and_status_reads_it():
    _, db = _fresh_db()
    user = _user(db, "ali")
    body = ll.ActivateIn(slug="GTA V", title="GTA V", steam_appid=271590, listing_id=0)
    out = ll.activate(body, user=user, db=db)
    lic = out["license"]
    assert out["ok"] is True
    assert lic["license_id"] > 0
    assert lic["id"] == lic["license_id"]
    assert lic["slug"] == "gta v"
    assert lic["steam_appid"] == 271590
    assert lic["account"] == "ali"
    assert lic["active"] is True
    token = lic["token"]
    assert token and lic["license_token"] == token
    assert "token" in out and out["token"] == token

    row = db.get(LauncherLicense, lic["license_id"])
    assert row.user_id == user.id
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in (row.token_hash or "")
    assert row.token_prefix == token[:8]

    st = ll.status(license_id=lic["license_id"], user=user, db=db)
    assert st["licensed"] is True
    assert st["license"]["license_id"] == lic["license_id"]
    assert "token" not in st["license"]

    by_slug = ll.status(slug="GTA V", user=user, db=db)
    assert by_slug["licensed"] is True and by_slug["license"]["license_id"] == lic["license_id"]
    by_appid = ll.status(steam_appid=271590, user=user, db=db)
    assert by_appid["licensed"] is True
    all_l = ll.status(user=user, db=db)
    assert all_l["licensed"] is True and all_l["count"] == 1


def test_reactivate_same_game_keeps_id_and_rotates_token():
    _, db = _fresh_db()
    user = _user(db, "sara")
    first = ll.activate(ll.ActivateIn(slug="hollow-knight", title="Hollow Knight"), user=user, db=db)["license"]
    second = ll.activate(ll.ActivateIn(slug="hollow-knight", title="Hollow Knight"), user=user, db=db)["license"]
    assert first["license_id"] == second["license_id"]
    assert first["token"] != second["token"]
    assert db.query(LauncherLicense).filter(LauncherLicense.user_id == user.id).count() == 1
    row = db.get(LauncherLicense, second["license_id"])
    assert row.token_hash == hashlib.sha256(second["token"].encode()).hexdigest()


def test_listing_fills_slug_title_and_appid_only_for_matching_account():
    _, db = _fresh_db()
    listing = DownloadListing(slug="deadlock", title="Deadlock", kind="game", source_site_name="x", steam_appid=1422450, status="approved")
    db.add(listing)
    db.commit()
    db.refresh(listing)

    a = _user(db, "a")
    b = _user(db, "b")
    lic = ll.activate(ll.ActivateIn(listing_id=listing.id), user=a, db=db)["license"]
    assert lic["slug"] == "deadlock"
    assert lic["title"] == "Deadlock"
    assert lic["steam_appid"] == 1422450
    assert lic["listing_id"] == listing.id

    # Another account does not see or reuse a's license.
    other = ll.status(listing_id=listing.id, user=b, db=db)
    assert other["licensed"] is False and other["license"] is None
    b_lic = ll.activate(ll.ActivateIn(listing_id=listing.id), user=b, db=db)["license"]
    assert b_lic["license_id"] != lic["license_id"]


def test_expired_or_revoked_license_reports_not_licensed_and_reactivate_revives():
    _, db = _fresh_db()
    user = _user(db, "reza")
    lic = ll.activate(ll.ActivateIn(slug="doom", title="DOOM"), user=user, db=db)["license"]
    row = db.get(LauncherLicense, lic["license_id"])
    row.expires_at = ll._now() - timedelta(days=1)
    db.commit()
    st = ll.status(slug="doom", user=user, db=db)
    assert st["licensed"] is False and st["license"]["license_id"] == lic["license_id"]
    assert ll.status(license_id=lic["license_id"], user=user, db=db)["licensed"] is False

    again = ll.activate(ll.ActivateIn(slug="doom", title="DOOM"), user=user, db=db)
    db.refresh(row)
    assert again["license"]["license_id"] == lic["license_id"]
    assert again["license"]["active"] is True
    assert ll.status(slug="doom", user=user, db=db)["licensed"] is True
    assert ll.status(user=user, db=db)["count"] == 1


def test_activate_rejects_empty_game():
    _, db = _fresh_db()
    user = _user(db, "x")
    _expect_http(lambda: ll.activate(ll.ActivateIn(), user=user, db=db), 400)


def test_session_token_as_bearer_authenticates_quick_signin():
    _, db = _fresh_db()
    user = _user(db, "quick")
    raw_session = "session-token-value-1234567890"
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    db.add(SessionToken(token_hash=digest_token(raw_session), user_id=user.id,
                        expires_at=now + timedelta(days=1), created_at=now, last_seen_at=now))
    db.commit()
    req = _Req(headers={"authorization": f"Bearer {raw_session}"})
    got = deps.token_user(req, Response(), db)
    assert got.id == user.id
    assert getattr(req.state, "auth_method", "") == "session"

    # Cookie session also still works.
    req2 = _Req(cookies={deps.COOKIE_NAME: raw_session})
    assert deps.token_user(req2, Response(), db).id == user.id

    # And the license route works with that session token as Bearer.
    out = ll.activate(ll.ActivateIn(slug="x-game", title="X Game"), user=got, db=db)
    assert out["license"]["license_id"] > 0


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("OK", name)
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print("FAIL", name, type(exc).__name__, exc)
    raise SystemExit(1 if failures else 0)
