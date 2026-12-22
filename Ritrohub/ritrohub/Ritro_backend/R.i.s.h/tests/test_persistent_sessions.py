from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import SessionToken
from app.core.security import digest_token


def test_login_sets_persistent_http_only_cookie_and_me_refreshes_it(monkeypatch):
    monkeypatch.setattr(settings, "email_verification_required", False)
    monkeypatch.setattr(settings, "session_days", 30)
    monkeypatch.setattr(settings, "session_absolute_days", 30)
    suffix = uuid.uuid4().hex[:10]
    payload = {
        "email": f"persistent-{suffix}@example.com",
        "username": f"persistent_{suffix}",
        "display_name": "Persistent User",
        "password": "safe-test-password-123",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=payload)
        assert registered.status_code == 201
        cookie = registered.headers.get("set-cookie", "")
        assert "ritro_session=" in cookie
        assert "Max-Age=2592000" in cookie
        assert "httponly" in cookie.lower()
        assert "samesite=lax" in cookie.lower()

        token = client.cookies.get("ritro_session")
        assert token
        with SessionLocal() as db:
            row = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(token)).one()
            row.expires_at = datetime.now(timezone.utc) + timedelta(days=2)
            db.commit()

        # The cookie remains valid across requests and its server-side expiry slides forward.
        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["user"]["username"] == payload["username"]
        assert "Max-Age=2592000" in me.headers.get("set-cookie", "")

        with SessionLocal() as db:
            row = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(token)).one()
            expiry = row.expires_at
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            assert expiry > datetime.now(timezone.utc) + timedelta(days=29)


def test_logout_revokes_persistent_session(monkeypatch):
    monkeypatch.setattr(settings, "email_verification_required", False)
    suffix = uuid.uuid4().hex[:10]
    payload = {
        "email": f"logout-{suffix}@example.com",
        "username": f"logout_{suffix}",
        "display_name": "Logout Test",
        "password": "safe-test-password-123",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=payload)
        assert registered.status_code == 201
        token = client.cookies.get("ritro_session")
        assert token
        with SessionLocal() as db:
            row = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(token)).one_or_none()
            assert row is not None
        logged_out = client.post("/api/auth/logout")
        assert logged_out.status_code == 200
        assert client.get("/api/auth/me").status_code == 401
        with SessionLocal() as db:
            row = db.query(SessionToken).filter(SessionToken.token_hash == digest_token(token)).one_or_none()
            assert row is None
