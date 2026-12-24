"""Stage 19 API tests: Steam sign-in/link, phone OTP, roles. Steam and SMS are replaced by fakes (no network)."""
import random, urllib.parse, uuid
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.core.rate_limit import limiter
from app.api import steam as steam_api
from app.services import steam_openid as so
from app.services import otp_flow


def fresh_steam_id():
    return "76561198" + "".join(random.choice("0123456789") for _ in range(9))


def start_login(client):
    r = client.get("/api/auth/steam/login", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("https://steamcommunity.com/openid/login?")
    rt = urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers["location"]).query)["openid.return_to"][0]
    return urllib.parse.parse_qs(urllib.parse.urlsplit(rt).query)["s"][0]


def fake_steam(monkeypatch, steam_id, persona="Gabe"):
    monkeypatch.setattr(steam_api.so, "verify_callback", lambda params, rt, **kw: steam_id)
    monkeypatch.setattr(steam_api.so, "fetch_player_summary", lambda sid, key, **kw: {"persona": persona, "avatar_url": "https://avatars.steamstatic.com/x_full.jpg", "profile_url": "https://steamcommunity.com/id/x/"})
    monkeypatch.setattr(settings, "steam_api_key", "test-key")


def register(client, suffix=None):
    suffix = suffix or uuid.uuid4().hex[:10]
    settings.email_verification_required = False
    r = client.post("/api/auth/register", json={"email": f"t-{suffix}@example.com", "username": f"t_{suffix}", "display_name": "T", "password": "safe-test-password-123"})
    assert r.status_code == 201, r.text
    return suffix


def test_steam_signup_then_login_again(monkeypatch):
    sid = fresh_steam_id(); fake_steam(monkeypatch, sid)
    with TestClient(app) as c:
        nonce = start_login(c)
        r = c.get("/api/auth/steam/callback", params={"s": nonce}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"
        me = c.get("/api/auth/me").json()["user"]
        assert me["steam"]["linked"] and me["steam"]["id"] == sid and me["email"] is None and me["role"] == "creator"
        assert me["avatar_url"].startswith("https://avatars.steamstatic.com/") and me["sign_in_methods"] == ["steam"]
    with TestClient(app) as c2:                       # second sign-in reuses the same account
        r = c2.get("/api/auth/steam/callback", params={"s": start_login(c2)}, follow_redirects=False)
        assert r.headers["location"] == "/"
        assert c2.get("/api/auth/me").json()["user"]["id"] == me["id"]


def test_steam_callback_needs_flow_cookie_and_matching_nonce(monkeypatch):
    fake_steam(monkeypatch, fresh_steam_id())
    with TestClient(app) as c:
        r = c.get("/api/auth/steam/callback", params={"s": "x"}, follow_redirects=False)
        assert r.headers["location"] == "/auth?steam_error=expired"
        start_login(c)
        r = c.get("/api/auth/steam/callback", params={"s": "not-the-nonce"}, follow_redirects=False)
        assert r.headers["location"] == "/auth?steam_error=invalid"
        assert "ritro_session" not in c.cookies


def test_steam_verification_failure_creates_nothing(monkeypatch):
    def boom(*a, **k): raise so.SteamOpenIDError("not_valid")
    monkeypatch.setattr(steam_api.so, "verify_callback", boom)
    with TestClient(app) as c:
        r = c.get("/api/auth/steam/callback", params={"s": start_login(c)}, follow_redirects=False)
        assert r.headers["location"] == "/auth?steam_error=invalid"
        assert c.get("/api/auth/me").status_code == 401


def test_link_steam_to_existing_account_and_conflict(monkeypatch):
    sid = fresh_steam_id(); fake_steam(monkeypatch, sid)
    with TestClient(app) as a, TestClient(app) as b:
        register(a); register(b)
        url = a.post("/api/auth/steam/link-start").json()["url"]
        nonce = urllib.parse.parse_qs(urllib.parse.urlsplit(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["openid.return_to"][0]).query)["s"][0]
        r = a.get("/api/auth/steam/callback", params={"s": nonce}, follow_redirects=False)
        assert r.headers["location"] == "/auth?steam=linked"
        assert a.get("/api/auth/me").json()["user"]["steam"]["id"] == sid
        url = b.post("/api/auth/steam/link-start").json()["url"]
        nonce = urllib.parse.parse_qs(urllib.parse.urlsplit(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["openid.return_to"][0]).query)["s"][0]
        r = b.get("/api/auth/steam/callback", params={"s": nonce}, follow_redirects=False)
        assert r.headers["location"] == "/auth?steam_error=in_use"
        # a can unlink because it still has a password
        assert a.delete("/api/account/steam").status_code == 200
        assert a.get("/api/auth/me").json()["user"]["steam"]["linked"] is False


def test_cannot_unlink_only_sign_in_method(monkeypatch):
    fake_steam(monkeypatch, fresh_steam_id())
    with TestClient(app) as c:
        c.get("/api/auth/steam/callback", params={"s": start_login(c)}, follow_redirects=False)
        assert c.delete("/api/account/steam").status_code == 400


def test_link_start_requires_login():
    with TestClient(app) as c:
        assert c.post("/api/auth/steam/link-start").status_code == 401


def _phone(monkeypatch):
    monkeypatch.setattr(settings, "phone_login_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "console")
    monkeypatch.setattr(otp_flow.ph, "generate_code", lambda n=6: "123456")
    monkeypatch.setattr(settings, "otp_resend_seconds", 0)
    return "09" + "".join(random.choice("0123456789") for _ in range(9))


def test_phone_login_flow(monkeypatch):
    phone = _phone(monkeypatch)
    with TestClient(app) as c:
        assert c.get("/api/auth/options").json()["phone"] is True
        assert c.post("/api/auth/phone/request", json={"phone": phone}).status_code == 200
        assert c.post("/api/auth/phone/verify", json={"phone": phone, "code": "000000"}).status_code == 400
        r = c.post("/api/auth/phone/verify", json={"phone": phone, "code": "123456"})
        assert r.status_code == 200, r.text
        u = r.json()["user"]
        assert u["phone"]["linked"] and u["email"] is None and u["sign_in_methods"] == ["phone"]
        assert c.post("/api/auth/phone/verify", json={"phone": phone, "code": "123456"}).status_code == 400   # code is single-use


def test_phone_code_locks_after_too_many_wrong_attempts(monkeypatch):
    phone = _phone(monkeypatch)
    with TestClient(app) as c:
        c.post("/api/auth/phone/request", json={"phone": phone})
        for _ in range(settings.otp_max_attempts):
            limiter._events.clear()
            assert c.post("/api/auth/phone/verify", json={"phone": phone, "code": "999999"}).status_code == 400
        limiter._events.clear()
        assert c.post("/api/auth/phone/verify", json={"phone": phone, "code": "123456"}).status_code == 400


def test_phone_resend_cooldown_and_validation(monkeypatch):
    phone = _phone(monkeypatch)
    monkeypatch.setattr(settings, "otp_resend_seconds", 60)
    with TestClient(app) as c:
        assert c.post("/api/auth/phone/request", json={"phone": "12345678"}).status_code == 422
        assert c.post("/api/auth/phone/request", json={"phone": phone}).status_code == 200
        assert c.post("/api/auth/phone/request", json={"phone": phone}).status_code == 429


def test_phone_endpoints_answer_503_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "phone_login_enabled", False)
    monkeypatch.setattr(settings, "telegram_phone_login_enabled", False)
    with TestClient(app) as c:
        assert c.get("/api/auth/options").json()["phone"] is False
        assert c.post("/api/auth/phone/request", json={"phone": "09123456789"}).status_code == 503


def test_password_login_refuses_passwordless_accounts(monkeypatch):
    phone = _phone(monkeypatch)
    with TestClient(app) as c:
        c.post("/api/auth/phone/request", json={"phone": phone})
        c.post("/api/auth/phone/verify", json={"phone": phone, "code": "123456"})
        assert c.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 401


def test_admin_role_management_and_disable():
    settings.email_verification_required = False
    with TestClient(app) as user_c, TestClient(app) as admin_c, TestClient(app) as owner_c:
        register(user_c); uid = user_c.get("/api/auth/me").json()["user"]["id"]
        register(admin_c); aid = admin_c.get("/api/auth/me").json()["user"]["id"]
        register(owner_c); oid = owner_c.get("/api/auth/me").json()["user"]["id"]
        from app.db.session import SessionLocal
        from app.models import User
        with SessionLocal() as db:
            db.get(User, aid).role = "admin"
            db.get(User, oid).role = "owner"
            db.commit()
        assert user_c.patch(f"/api/admin/users/{uid}", json={"role": "admin"}).status_code == 403
        assert admin_c.patch(f"/api/admin/users/{aid}", json={"role": "creator"}).status_code == 403
        assert admin_c.patch(f"/api/admin/users/{uid}", json={"role": "moderator"}).status_code == 403
        assert owner_c.patch(f"/api/admin/users/{uid}", json={"role": "moderator"}).status_code == 200
        assert owner_c.patch(f"/api/admin/users/{uid}", json={"role": "superuser"}).status_code == 422
        assert user_c.get("/api/admin/reports").status_code == 200 and user_c.get("/api/admin/reports").json()["items"] == []
        assert user_c.get("/api/admin/users").status_code == 403
        assert owner_c.patch(f"/api/admin/users/{aid}", json={"role": "creator"}).status_code == 200
        assert owner_c.get('/api/admin/admins').status_code == 200
        assert owner_c.patch(f"/api/admin/users/{uid}", json={"is_active": False}).status_code == 200
        assert user_c.get("/api/auth/me").status_code == 401
        assert any(i["action"] == "admin.user_disable" for i in owner_c.get("/api/admin/audit").json()["items"])

