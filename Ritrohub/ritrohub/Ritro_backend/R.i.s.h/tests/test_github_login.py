from fastapi.testclient import TestClient
from app.core.config import settings
from app.main import app


def test_github_is_not_advertised_until_fully_configured(monkeypatch):
    monkeypatch.setattr(settings, "github_login_enabled", True)
    monkeypatch.setattr(settings, "github_client_id", "client-id")
    monkeypatch.setattr(settings, "github_client_secret", "")
    with TestClient(app) as client:
        response = client.get("/api/auth/options")
    assert response.status_code == 200
    assert response.json()["github"] is False


def test_github_login_redirect_uses_state_cookie(monkeypatch):
    monkeypatch.setattr(settings, "github_login_enabled", True)
    monkeypatch.setattr(settings, "github_client_id", "test-client-id")
    monkeypatch.setattr(settings, "github_client_secret", "test-client-secret")
    monkeypatch.setattr(settings, "public_base_url", "https://ritro.example")
    monkeypatch.setattr(settings, "cookie_secure", True)
    with TestClient(app) as client:
        response = client.get("/api/auth/github/login", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("https://github.com/login/oauth/authorize?")
    assert "client_id=test-client-id" in response.headers["location"]
    assert "redirect_uri=https%3A%2F%2Fritro.example%2Fapi%2Fauth%2Fgithub%2Fcallback" in response.headers["location"]
    assert "ritro_github_flow" in response.headers["set-cookie"]


def test_github_callback_rejects_state_mismatch(monkeypatch):
    monkeypatch.setattr(settings, "github_login_enabled", True)
    monkeypatch.setattr(settings, "github_client_id", "test-client-id")
    monkeypatch.setattr(settings, "github_client_secret", "test-client-secret")
    monkeypatch.setattr(settings, "public_base_url", "https://ritro.example")
    with TestClient(app) as client:
        start = client.get("/api/auth/github/login", follow_redirects=False)
        callback = client.get("/api/auth/github/callback?code=sample&state=not-the-state", follow_redirects=False)
    assert start.status_code == 303
    assert callback.status_code == 303
    assert callback.headers["location"].endswith("/auth?github_error=state")

