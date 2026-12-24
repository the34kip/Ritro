"""QR sign-in + Telegram-delivered phone login (24 Dec owner-approved auth features).

Telegram sendMessage is replaced by a fake; nothing reaches the network. Every row the
test creates is removed at the end so running against a shared database stays clean.
"""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import digest_token, new_session_token
from app.db.session import SessionLocal
from app.main import app
from app.models import (AppSetting, LoginQrRequest, PhoneOtp, SessionToken, TelegramPhoneLink, User)
from app.services import otp_flow, telegram_bridge
from app.services.qr_render import qr_svg

BOT_TOKEN = "123456:TEST-bot-token-for-tests-only"


@pytest.fixture(autouse=True)
def _no_bot_poller(monkeypatch):
    # Keep the API's own Python poller off while the fake panel token is set.
    monkeypatch.setenv("RIT_BOT_ENABLED", "0")
    yield


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _mk_user(phone: str | None = None, username: str | None = None):
    suffix = uuid.uuid4().hex[:10]
    with SessionLocal() as db:
        user = User(email=None, password_hash=None, username=username or f"qr_{suffix}",
                    display_name="QR Test", phone=phone, phone_verified=bool(phone), role="member")
        db.add(user); db.commit(); db.refresh(user)
        return user.id, user.username


def _bot_settings():
    with SessionLocal() as db:
        row = db.get(AppSetting, "telegram_bot_token")
        old = row.value if row is not None else None
        if row is None:
            db.add(AppSetting(key="telegram_bot_token", value=BOT_TOKEN))
        else:
            row.value = BOT_TOKEN
        db.commit()
    return old


def _restore_bot_settings(old):
    with SessionLocal() as db:
        row = db.get(AppSetting, "telegram_bot_token")
        if row is None:
            return
        if old is None:
            db.delete(row); db.commit()
        else:
            row.value = old; db.commit()


def _cleanup(phones=(), chats=(), tokens=(), users=(), usernames=()):
    with SessionLocal() as db:
        if phones:
            db.query(TelegramPhoneLink).filter(TelegramPhoneLink.phone.in_(list(phones))).delete(synchronize_session=False)
            db.query(PhoneOtp).filter(PhoneOtp.phone.in_(list(phones))).delete(synchronize_session=False)
        if chats:
            db.query(TelegramPhoneLink).filter(TelegramPhoneLink.chat_id.in_(list(chats))).delete(synchronize_session=False)
        if tokens:
            db.query(LoginQrRequest).filter(LoginQrRequest.token_hash.in_([_hash(t) for t in tokens])).delete(synchronize_session=False)
        if users:
            db.query(SessionToken).filter(SessionToken.user_id.in_(list(users))).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(list(users))).delete(synchronize_session=False)
        if usernames:
            db.query(User).filter(User.username.in_(list(usernames))).delete(synchronize_session=False)
        db.commit()


def _fresh_phone() -> str:
    # Unique Iranian mobile: 09 + 9 digits derived from a uuid.
    digits = "".join(ch for ch in uuid.uuid4().hex if ch.isdigit())
    return "+989" + (digits + "100000000")[:9]


def test_qr_svg_is_self_contained_svg():
    svg = qr_svg("https://t.me/Ritro_peak_bot?start=qr_test")
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert 'fill="#000000"' in svg and "viewBox=" in svg
    assert svg == qr_svg("https://t.me/Ritro_peak_bot?start=qr_test")


def test_qr_site_confirm_and_poll_consumes_once(monkeypatch):
    old = _bot_settings()
    uid, username = _mk_user()
    token = None
    try:
        with TestClient(app) as phone, TestClient(app) as desktop:
            phone.cookies.set("ritro_session", _session_for(uid))
            started = desktop.post("/api/auth/qr/start", json={"purpose": "site", "label": "Chrome on Windows"})
            assert started.status_code == 200, started.text
            data = started.json()
            token = data["token"]
            assert data["qr_svg"].startswith("<svg") and "/login/qr?t=" in data["confirm_url"]
            assert data["telegram_url"].startswith("https://t.me/Ritro_peak_bot?start=qr_")
            poll = desktop.get("/api/auth/qr/poll", params={"token": token, "secret": data["poll_secret"]})
            assert poll.status_code == 200 and poll.json()["status"] == "pending"
            # wrong poll secret is refused
            bad = desktop.get("/api/auth/qr/poll", params={"token": token, "secret": "x" * 20})
            assert bad.status_code == 403
            # the phone (signed in) sees the request and confirms it
            info = phone.get("/api/auth/qr/info", params={"token": token})
            assert info.status_code == 200 and info.json()["status"] == "pending"
            assert info.json()["purpose"] == "site" and info.json()["label"] == "Chrome on Windows"
            confirmed = phone.post("/api/auth/qr/confirm", json={"token": token})
            assert confirmed.status_code == 200, confirmed.text
            assert confirmed.json()["username"] == username
            done = desktop.get("/api/auth/qr/poll", params={"token": token, "secret": data["poll_secret"]})
            assert done.status_code == 200, done.text
            body = done.json()
            assert body["status"] == "ok" and body["user"]["username"] == username
            assert body["session_token"] and "ritro_session" in desktop.cookies
            again = desktop.get("/api/auth/qr/poll", params={"token": token, "secret": data["poll_secret"]})
            assert again.json()["status"] == "consumed"
            # a second confirm on a consumed token is refused
            late = phone.post("/api/auth/qr/confirm", json={"token": token})
            assert late.status_code == 409
    finally:
        _restore_bot_settings(old)
        _cleanup(users=[uid], tokens=[token] if token else [])


def _session_for(uid: int) -> str:
    raw = new_session_token()
    with SessionLocal() as db:
        db.add(SessionToken(token_hash=digest_token(raw), user_id=uid,
                            expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        db.commit()
    return raw


def test_qr_bot_confirm_with_contact_phone_creates_account(monkeypatch):
    old = _bot_settings()
    phone = _fresh_phone()
    chat = "9" + uuid.uuid4().hex[:11]
    token = None
    username = ""
    try:
        with TestClient(app) as desktop:
            started = desktop.post("/api/auth/qr/start", json={"purpose": "launcher", "label": "Ritro launcher"})
            assert started.status_code == 200
            token = started.json()["token"]
            headers = {"X-Bot-Token": BOT_TOKEN}
            # wrong bot token is refused
            assert desktop.post("/api/auth/qr/bot/info", json={"token": token, "chat_id": chat},
                                headers={"X-Bot-Token": "nope"}).status_code == 401
            info = desktop.post("/api/auth/qr/bot/info", json={"token": token, "chat_id": chat}, headers=headers)
            assert info.status_code == 200 and info.json()["status"] == "pending" and info.json()["linked"] is False
            need = desktop.post("/api/auth/qr/bot/confirm", json={"token": token, "chat_id": chat}, headers=headers)
            assert need.status_code == 409 and need.json()["detail"]["code"] == "phone_required"
            yes = desktop.post("/api/auth/qr/bot/confirm",
                               json={"token": token, "chat_id": chat, "phone": phone}, headers=headers)
            assert yes.status_code == 200, yes.text
            username = yes.json()["username"]
            done = desktop.get("/api/auth/qr/poll", params={"token": token, "secret": started.json()["poll_secret"]})
            assert done.status_code == 200 and done.json()["status"] == "ok"
            assert done.json()["user"]["username"] == username
            status = desktop.post("/api/auth/telegram/status", json={"chat_id": chat}, headers=headers)
            assert status.status_code == 200 and status.json()["linked"] is True
    finally:
        _restore_bot_settings(old)
        _cleanup(phones=[phone], chats=[chat], tokens=[token] if token else [], usernames=[username] if username else [])


def test_phone_login_code_sent_in_telegram_when_linked(monkeypatch):
    old = _bot_settings()
    phone = _fresh_phone()
    chat = "8" + uuid.uuid4().hex[:11]
    sent = {}
    created_username = ""

    def fake_send(db, chat_id, text, **kwargs):
        sent["chat_id"] = chat_id
        sent["text"] = text
        return {}

    monkeypatch.setattr(settings, "otp_resend_seconds", 0)
    monkeypatch.setattr(settings, "otp_max_per_hour", 20)
    monkeypatch.setattr(otp_flow.settings, "telegram_phone_login_enabled", True)
    monkeypatch.setattr(telegram_bridge, "send_text", fake_send)
    monkeypatch.setattr(otp_flow.ph, "generate_code", lambda n=6: "654321")
    try:
        with TestClient(app) as c:
            headers = {"X-Bot-Token": BOT_TOKEN}
            link = c.post("/api/auth/telegram/link", headers=headers,
                          json={"chat_id": chat, "telegram_user_id": "42", "username": "tester", "phone": phone})
            assert link.status_code == 200, link.text
            assert link.json()["has_account"] is False and link.json()["phone_masked"].startswith("+98")
            opts = c.get("/api/auth/options").json()
            assert opts["phone"] is True and opts["phone_telegram"] is True and opts["qr"] is True
            res = c.post("/api/auth/phone/request", json={"phone": phone})
            assert res.status_code == 200, res.text
            assert res.json()["channel"] == "telegram"
            assert sent.get("chat_id") == chat and "654321" in sent.get("text", "")
            verify = c.post("/api/auth/phone/verify", json={"phone": phone, "code": "654321"})
            assert verify.status_code == 200, verify.text
            created = verify.json()["user"]
            created_username = created["username"]
            assert created["phone"]["linked"] is True and created["sign_in_methods"] == ["phone"]
            with SessionLocal() as db:
                row = db.query(TelegramPhoneLink).filter(TelegramPhoneLink.chat_id == chat).first()
                assert row is not None and row.user_id is not None
            # fallback info for a number that never started the bot
            other_phone = _fresh_phone()
            miss = c.post("/api/auth/phone/request", json={"phone": other_phone})
            assert miss.status_code == 409
            detail = miss.json()["detail"]
            assert detail["fallback"] == "telegram" and "Ritro_peak_bot" in detail["bot_url"]
            _cleanup(phones=[other_phone])
    finally:
        _restore_bot_settings(old)
        _cleanup(phones=[phone], chats=[chat], usernames=[created_username] if created_username else [])


def test_qr_expires_and_cannot_be_confirmed(monkeypatch):
    old = _bot_settings()
    uid, _ = _mk_user()
    token = None
    try:
        with TestClient(app) as phone, TestClient(app) as desktop:
            phone.cookies.set("ritro_session", _session_for(uid))
            monkeypatch.setattr(settings, "qr_login_ttl_seconds", 30)
            started = desktop.post("/api/auth/qr/start", json={"purpose": "site"}).json()
            token = started["token"]
            with SessionLocal() as db:
                row = db.query(LoginQrRequest).filter(LoginQrRequest.token_hash == _hash(token)).first()
                row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                db.commit()
            poll = desktop.get("/api/auth/qr/poll", params={"token": token, "secret": started["poll_secret"]})
            assert poll.json()["status"] == "expired"
            conf = phone.post("/api/auth/qr/confirm", json={"token": token})
            assert conf.status_code == 409
    finally:
        _restore_bot_settings(old)
        _cleanup(users=[uid], tokens=[token] if token else [])
