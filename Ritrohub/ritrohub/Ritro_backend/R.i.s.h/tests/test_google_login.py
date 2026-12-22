"""Google sign-in API tests. Google's token check is replaced by a fake (no network, no real Google account)."""
import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.api import google as google_api
from app.services import google_oidc as go

CRED = "x" * 120   # the API only length-checks it; the (patched) verifier decides


def info(sub=None, email=None, verified=True, name="Ali Rezai", picture="https://lh3.googleusercontent.com/a/x"):
    sub = sub or uuid.uuid4().hex[:18]
    email = email if email is not None else f"g-{sub}@example.com"
    return {"sub": sub, "email": email, "email_verified": bool(email and verified), "name": name, "picture": picture}


def enable(monkeypatch, result):
    monkeypatch.setattr(settings, "google_login_enabled", True)
    monkeypatch.setattr(settings, "google_client_id", "123-abc.apps.googleusercontent.com")
    def fake(token, client_id, nonce="", **kw):
        if isinstance(result, Exception): raise result
        return result
    monkeypatch.setattr(google_api.go, "verify_id_token", fake)


def start(c):
    r = c.get("/api/auth/google/config")
    assert r.status_code == 200 and r.json()["enabled"] and r.json()["client_id"].endswith(".apps.googleusercontent.com")
    return r.json()


def test_disabled_by_default_returns_404(monkeypatch):
    monkeypatch.setattr(settings, "google_login_enabled", False)
    monkeypatch.setattr(settings, "password_login_enabled", False)
    with TestClient(app) as c:
        assert c.get("/api/auth/google/config").json() == {"enabled": False}
        assert c.post("/api/auth/google", json={"credential": CRED}).status_code == 404
        assert c.get("/api/auth/options").json()["google"] is False
        assert c.get("/api/auth/options").json()["password"] is False


def test_signup_then_login_again(monkeypatch):
    i = info(); enable(monkeypatch, i)
    with TestClient(app) as c:
        start(c)
        r = c.post("/api/auth/google", json={"credential": CRED})
        assert r.status_code == 200 and r.json()["created"] is True
        me = c.get("/api/auth/me").json()["user"]
        assert me["email"] == i["email"] and me["email_verified"] and me["google"]["linked"] and me["sign_in_methods"] == ["google"]
        assert me["avatar_url"].startswith("https://lh3.googleusercontent.com/")
    with TestClient(app) as c2:
        start(c2)
        r = c2.post("/api/auth/google", json={"credential": CRED})
        assert r.status_code == 200 and r.json()["created"] is False


def test_requires_fresh_nonce_cookie(monkeypatch):
    enable(monkeypatch, info())
    with TestClient(app) as c:
        assert c.post("/api/auth/google", json={"credential": CRED}).status_code == 400   # never called /config


def test_bad_token_is_rejected(monkeypatch):
    enable(monkeypatch, go.GoogleAuthError("wrong issuer"))
    with TestClient(app) as c:
        start(c)
        r = c.post("/api/auth/google", json={"credential": CRED})
        assert r.status_code == 401 and "wrong issuer" not in r.text


def test_matching_verified_email_links_existing_password_account(monkeypatch):
    settings.email_verification_required = True
    sfx = uuid.uuid4().hex[:8]; email = f"e-{sfx}@example.com"
    with TestClient(app) as c:
        settings.email_verification_required = False
        assert c.post("/api/auth/register", json={"email": email, "username": f"u_{sfx}", "display_name": "U", "password": "safe-test-password-123"}).status_code == 201
    # verification was not enforced when this account was made, so its e-mail is unproven: no automatic merge
    enable(monkeypatch, info(email=email))
    with TestClient(app) as c:
        start(c)
        r = c.post("/api/auth/google", json={"credential": CRED})
        assert r.status_code == 409
    settings.email_verification_required = True
    from app.db.session import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).first(); u.email_verified = True; db.commit()
    with TestClient(app) as c:
        start(c)
        r = c.post("/api/auth/google", json={"credential": CRED})
        assert r.status_code == 200 and r.json()["created"] is False
        assert set(c.get("/api/auth/me").json()["user"]["sign_in_methods"]) == {"password", "google"}


def test_unverified_squatter_loses_password_when_real_owner_signs_in(monkeypatch):
    settings.email_verification_required = True
    sfx = uuid.uuid4().hex[:8]; email = f"s-{sfx}@example.com"
    from app.db.session import SessionLocal
    from app.models import User
    from app.core.security import hash_password
    with SessionLocal() as db:
        db.add(User(email=email, username=f"sq_{sfx}", display_name="x", password_hash=hash_password("attacker-password-1"), email_verified=False)); db.commit()
    enable(monkeypatch, info(email=email))
    with TestClient(app) as c:
        start(c)
        assert c.post("/api/auth/google", json={"credential": CRED}).status_code == 200
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).first()
        assert u.password_hash is None and u.email_verified and u.google_sub


def test_link_unlink_and_only_method_guard(monkeypatch):
    i = info(); enable(monkeypatch, i)
    sfx = uuid.uuid4().hex[:8]
    with TestClient(app) as c:
        settings.email_verification_required = False
        assert c.post("/api/auth/register", json={"email": f"l-{sfx}@example.com", "username": f"l_{sfx}", "display_name": "L", "password": "safe-test-password-123"}).status_code == 201
        start(c)
        r = c.post("/api/account/google", json={"credential": CRED})
        assert r.status_code == 200 and r.json()["user"]["google"]["linked"]
        assert c.post("/api/account/google", json={"credential": CRED}).status_code == 409           # already connected
        assert c.delete("/api/account/google").status_code == 200                                    # password remains
    with TestClient(app) as g:   # Google-only account cannot unlink its only method
        start(g)
        enable(monkeypatch, info())
        g.post("/api/auth/google", json={"credential": CRED})
        assert g.delete("/api/account/google").status_code == 400


def test_google_account_cannot_be_linked_to_two_users(monkeypatch):
    i = info(); enable(monkeypatch, i)
    with TestClient(app) as a:
        start(a); assert a.post("/api/auth/google", json={"credential": CRED}).status_code == 200
    sfx = uuid.uuid4().hex[:8]
    with TestClient(app) as b:
        settings.email_verification_required = False
        b.post("/api/auth/register", json={"email": f"o-{sfx}@example.com", "username": f"o_{sfx}", "display_name": "O", "password": "safe-test-password-123"})
        start(b)
        assert b.post("/api/account/google", json={"credential": CRED}).status_code == 409


def test_password_auth_can_be_disabled_for_google_only_policy(monkeypatch):
    monkeypatch.setattr(settings, "password_login_enabled", False)
    with TestClient(app) as c:
        assert c.get("/api/auth/options").json()["password"] is False
        assert c.post("/api/auth/register", json={
            "email": "manual@example.com", "username": "manual_user",
            "display_name": "Manual", "password": "safe-test-password-123",
        }).status_code == 404
        assert c.post("/api/auth/login", json={
            "email": "manual@example.com", "password": "safe-test-password-123",
        }).status_code == 404
