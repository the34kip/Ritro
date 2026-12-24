"""Pure/sqlite tests for the launcher social security pass (EOS request, 2026-12-24).

No network, no pytest required:
``python tests/test_launcher_social_security_pure.py``
"""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
from sqlalchemy import Column, Integer, Table, create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.api import launcher_social as ls  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.core.security import digest_token  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.models import SessionToken, User  # noqa: E402
from app.services import api_tokens  # noqa: E402


class _Client:
    host = "127.0.0.1"


class _Req:
    def __init__(self, headers=None):
        self.headers = dict(headers or {})
        self.client = _Client()


def _fresh_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    if "users" not in ls.SocialBase.metadata.tables:
        Table("users", ls.SocialBase.metadata, Column("id", Integer, primary_key=True))
    ls.SocialBase.metadata.create_all(engine, checkfirst=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    db = Session()
    limiter._events.clear()
    ls._tables_ready = True
    return engine, db


def _user(db, username, public_id, **kw):
    u = User(username=username, public_id=public_id, display_name=kw.pop("display_name", username), **kw)
    db.add(u)
    db.commit()
    return u


def _expect_http(fn, status):
    try:
        fn()
    except HTTPException as exc:
        assert exc.status_code == status, (exc.status_code, exc.detail)
        return exc
    raise AssertionError(f"expected HTTP {status}")


def test_find_user_rejects_numeric_database_ids():
    engine, db = _fresh_db()
    try:
        u = _user(db, "maya_k", "482913746582")
        assert ls._find_user(db, "482913746582").id == u.id
        assert ls._find_user(db, "@maya_k").id == u.id
        # The sequential database id used to work and allowed enumeration.
        assert ls._find_user(db, str(u.id)) is None
        assert ls._find_user(db, str(u.id + 1000)) is None
    finally:
        db.close()
        engine.dispose()


def test_ws_auth_checks_token_expiry_session_expiry_and_active():
    engine, db = _fresh_db()
    try:
        u = _user(db, "player_one", "111222333444")
        raw_token, token_row = api_tokens.create_token(db, u, "launcher test", days=1)
        assert ls._ws_auth(db, raw_token, "") is not None

        # Expired API token is refused (revoked is covered by api_tokens.lookup too).
        token_row.expires_at = ls.utcnow() - timedelta(seconds=5)
        db.commit()
        assert ls._ws_auth(db, raw_token, "") is None

        # Valid session cookie is accepted, in raw and in "ritro_session=..." form.
        raw_session = "session-token-abc"
        s = SessionToken(
            token_hash=digest_token(raw_session),
            user_id=u.id,
            expires_at=ls.utcnow() + timedelta(days=10),
            created_at=ls.utcnow(),
            last_seen_at=ls.utcnow(),
        )
        db.add(s)
        db.commit()
        assert ls._ws_auth(db, "", raw_session) is not None
        assert ls._ws_auth(db, "", f"ritro_session={raw_session}") is not None

        # Absolute expiry of the session is refused.
        s.expires_at = ls.utcnow() - timedelta(minutes=1)
        db.commit()
        assert ls._ws_auth(db, "", raw_session) is None

        # Idle expiry (expires_at in the future, last_seen old) is refused too.
        s.expires_at = ls.utcnow() + timedelta(days=10)
        s.last_seen_at = ls.utcnow() - timedelta(days=200)
        db.commit()
        assert ls._ws_auth(db, "", raw_session) is None

        # Inactive account is refused for both token and cookie.
        raw_token2, _ = api_tokens.create_token(db, u, "launcher test 2", days=1)
        s.last_seen_at = ls.utcnow()
        db.commit()
        u.is_active = False
        db.commit()
        assert ls._ws_auth(db, raw_token2, "") is None
        assert ls._ws_auth(db, "", raw_session) is None
    finally:
        db.close()
        engine.dispose()


def test_party_join_is_invite_only_and_party_state_requires_membership():
    engine, db = _fresh_db()
    try:
        host = _user(db, "host_user", "100000000001")
        guest = _user(db, "guest_user", "100000000002")
        stranger = _user(db, "stranger", "100000000003")
        party = ls._ensure_party(db, "ABC123", host.id, "Deadlock", 0, 0)
        db.commit()

        # No party is ever created through /party/join, and an unknown code is a 404.
        _expect_http(
            lambda: ls.party_join(ls.PartyIn(code="ZZZ999", title="Made up", appid=1),
                                  _Req(), stranger, db),
            404,
        )
        assert db.query(ls.Party).count() == 1

        # Not a member and no invite: 403.
        _expect_http(
            lambda: ls.party_join(ls.PartyIn(code="ABC123"), _Req(), stranger, db),
            403,
        )
        _expect_http(lambda: ls.party_join(ls.PartyIn(code="ABC123"), _Req(), guest, db), 403)

        # A live invite from the host allows the join and adds the membership row.
        inv = ls.Invite(from_user_id=host.id, to_user_id=guest.id, title="Deadlock",
                        room_code="ABC123", status="pending", created_at=ls.utcnow())
        db.add(inv)
        db.commit()
        payload = ls.party_join(ls.PartyIn(code="ABC123"), _Req(), guest, db)
        assert payload["code"] == "ABC123"
        assert any(m["user_id"] == guest.id for m in payload["members"])

        # Host and joined guest can read the party; a stranger cannot.
        assert ls.party_state("ABC123", host, db)["code"] == "ABC123"
        assert ls.party_state("ABC123", guest, db)["code"] == "ABC123"
        _expect_http(lambda: ls.party_state("ABC123", stranger, db), 403)
    finally:
        db.close()
        engine.dispose()


def test_playing_list_is_friends_only():
    engine, db = _fresh_db()
    try:
        viewer = _user(db, "viewer", "200000000001")
        friend = _user(db, "friend", "200000000002")
        stranger = _user(db, "stranger2", "200000000003")
        db.add(ls.Friend(requester_id=viewer.id, addressee_id=friend.id, status="accepted"))
        for u, title in ((friend, "Deadlock"), (stranger, "Counter-Strike"), (viewer, "Minecraft")):
            db.add(ls.Presence(user_id=u.id, status="playing", game_title=title, appid=1, slug=title.lower(),
                               updated_at=ls.utcnow()))
        db.commit()
        state = ls.social_state(user=viewer, db=db)
        ids = [row["user_id"] for row in state["playing"]]
        assert friend.id in ids
        assert stranger.id not in ids
        assert viewer.id not in ids
    finally:
        db.close()
        engine.dispose()


def test_service_token_auth_and_read_endpoints():
    engine, db = _fresh_db()
    try:
        old = getattr(settings, "eos_service_token", "")
        try:
            settings.eos_service_token = "eos-secret-token"
            assert ls.service_auth(_Req({"authorization": "Bearer eos-secret-token"})) is True
            assert ls.service_auth(_Req({"x-service-token": "eos-secret-token"})) is True
            _expect_http(lambda: ls.service_auth(_Req({"authorization": "Bearer wrong"})), 401)
            _expect_http(lambda: ls.service_auth(_Req({})), 401)

            a = _user(db, "eos_a", "300000000001")
            b = _user(db, "eos_b", "300000000002")
            db.add(ls.Friend(requester_id=a.id, addressee_id=b.id, status="accepted"))
            db.add(ls.Presence(user_id=a.id, status="playing", game_title="Dota 2", appid=570, slug="dota-2",
                               updated_at=ls.utcnow()))
            party = ls._ensure_party(db, "SVC123", a.id, "Dota 2", 570, 0)
            db.commit()

            players = ls.service_players(q="eos_", limit=10, offset=0, db=db)
            assert players["count"] == 2
            assert any(p["public_id"] == "300000000001" and p["status"] == "playing" for p in players["items"])
            assert all("email" not in p and "phone" not in p for p in players["items"])

            one = ls.service_player("300000000001", db=db)
            assert one["player"]["username"] == "eos_a"
            assert "300000000002" in one["friend_public_ids"]

            pairs = ls.service_friends(limit=50, offset=0, since=0, db=db)
            assert pairs["count"] == 1
            assert pairs["pairs"][0]["requester_public_id"] == "300000000001"

            party_list = ls.service_parties(active_minutes=1440, limit=50, db=db)
            assert party_list["count"] == 1 and party_list["parties"][0]["code"] == party.code
            assert ls.service_party("SVC123", db=db)["code"] == "SVC123"

            presence = ls.service_presence(minutes=90, limit=50, db=db)
            assert presence["count"] == 1 and presence["items"][0]["game_title"] == "Dota 2"

            # Unconfigured service token closes the endpoints instead of open access.
            settings.eos_service_token = ""
            _expect_http(lambda: ls.service_auth(_Req({"x-service-token": "anything"})), 503)
        finally:
            settings.eos_service_token = old
    finally:
        db.close()
        engine.dispose()


def test_wiring_migration_and_no_query_token():
    api_src = (ROOT / "app/api/launcher_social.py").read_text(encoding="utf-8")
    assert "query_params" not in api_src
    assert "service_router" in api_src and "x-service-token" in api_src
    assert "eos_service_token" in (ROOT / "app/core/config.py").read_text(encoding="utf-8")
    assert 'startswith("sqlite")' in api_src  # create_all only for local sqlite tests

    migration = (ROOT / "alembic/versions/0082_launcher_social.py").read_text(encoding="utf-8")
    assert 'revision = "0082_launcher_social"' in migration
    assert 'down_revision = "0081_listing_price"' in migration
    for table in ("launcher_friends", "launcher_presence", "launcher_chat", "launcher_invites",
                  "launcher_parties", "launcher_party_members", "launcher_lan"):
        assert table in migration, table

    env_example = ROOT / ".env.example"
    if env_example.exists():
        assert "EOS_SERVICE_TOKEN" in env_example.read_text(encoding="utf-8")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("ALL PASS")
