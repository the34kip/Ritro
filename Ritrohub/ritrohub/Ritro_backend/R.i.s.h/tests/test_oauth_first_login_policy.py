import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import hash_password, new_session_token, digest_token
from app.db.session import SessionLocal
from app.main import app
from app.models import User, SessionToken


def _user(*, github=False, steam=False, password=True):
    suffix = uuid.uuid4().hex[:10]
    user = User(email=f"oauth-policy-{suffix}@example.com", username=f"oauth_{suffix}",
                display_name="Policy Test", password_hash=hash_password("correct-password-123") if password else None,
                email_verified=True, github_id=("gh_" + suffix) if github else None, steam_id=("7656119" + suffix[:10]) if steam else None)
    with SessionLocal() as db:
        db.add(user); db.commit(); db.refresh(user)
        return user.id, user.username


def test_registration_is_blocked_until_github_or_steam_first_login(monkeypatch):
    monkeypatch.setattr(settings, "oauth_first_login_required", True)
    monkeypatch.setattr(settings, "password_login_enabled", True)
    with TestClient(app) as client:
        response = client.post("/api/auth/register", json={
            "email": f"new-{uuid.uuid4().hex[:8]}@example.com", "username": "new_ritro_user",
            "display_name": "New", "password": "correct-password-123"})
    assert response.status_code == 403
    assert "GitHub" in response.json()["detail"] or "Steam" in response.json()["detail"]


def test_password_login_requires_provider_link_and_accepts_username(monkeypatch):
    monkeypatch.setattr(settings, "oauth_first_login_required", True)
    monkeypatch.setattr(settings, "password_login_enabled", True)
    _, unlinked_name = _user(github=False)
    _, linked_name = _user(github=True)
    _, steam_name = _user(steam=True)
    with TestClient(app) as client:
        denied = client.post("/api/auth/login", json={"email": unlinked_name, "password": "correct-password-123"})
        accepted = client.post("/api/auth/login", json={"email": linked_name, "password": "correct-password-123"})
        steam_accepted = client.post("/api/auth/login", json={"email": steam_name, "password": "correct-password-123"})
    assert denied.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["user"]["username"] == linked_name
    assert steam_accepted.status_code == 200


def test_oauth_user_can_set_password_for_later_username_login(monkeypatch):
    monkeypatch.setattr(settings, "oauth_first_login_required", True)
    monkeypatch.setattr(settings, "password_login_enabled", True)
    uid, username = _user(github=True, password=False)
    raw = new_session_token()
    with SessionLocal() as db:
        db.add(SessionToken(token_hash=digest_token(raw), user_id=uid,
                            expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
        db.commit()
    with TestClient(app) as client:
        client.cookies.set("ritro_session", raw)
        saved = client.post("/api/auth/set-password", json={"password": "new-safe-password-123"})
        client.cookies.clear()
        login = client.post("/api/auth/login", json={"email": username, "password": "new-safe-password-123"})
    assert saved.status_code == 200
    assert login.status_code == 200


def test_options_advertise_only_allowed_first_login_methods(monkeypatch):
    monkeypatch.setattr(settings, "oauth_first_login_required", True)
    monkeypatch.setattr(settings, "password_login_enabled", True)
    monkeypatch.setattr(settings, "google_login_enabled", True)
    monkeypatch.setattr(settings, "google_client_id", "configured-client")
    # Phone login and QR are verified methods the owner approved separately; with no
    # delivery configured they stay off even while the GitHub/Steam-first policy is on.
    monkeypatch.setattr(settings, "phone_login_enabled", False)
    monkeypatch.setattr(settings, "telegram_phone_login_enabled", False)
    with TestClient(app) as client:
        options = client.get("/api/auth/options").json()
    assert options["oauth_first_login_required"] is True
    assert options["password"] is True
    assert options["google"] is False
    assert options["phone"] is False
