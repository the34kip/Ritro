from datetime import datetime, timedelta, timezone
import hashlib
import secrets

import pytest
from fastapi import HTTPException

from app.api.auth import consume_token
from app.db.session import SessionLocal
from app.models import EmailActionToken, User


def _make_token(*, expired=False, active=True):
    raw = secrets.token_urlsafe(32)
    with SessionLocal() as db:
        user = User(
            email=f"token-{secrets.token_hex(6)}@example.test",
            username=f"tok_{secrets.token_hex(5)}",
            display_name="Token Test",
            is_active=active,
            email_verified=True,
        )
        db.add(user)
        db.flush()
        expiry = datetime.now(timezone.utc) - timedelta(minutes=1) if expired else datetime.now(timezone.utc) + timedelta(minutes=5)
        db.add(EmailActionToken(
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            user_id=user.id,
            purpose="reset",
            expires_at=expiry,
        ))
        db.commit()
        return raw, user.id


def test_action_token_is_consumed_once():
    raw, user_id = _make_token()
    with SessionLocal() as db:
        user = consume_token(db, raw, "reset")
        assert user.id == user_id
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc:
            consume_token(db, raw, "reset")
        assert exc.value.status_code == 400


def test_expired_action_token_is_rejected():
    raw, _ = _make_token(expired=True)
    with SessionLocal() as db:
        with pytest.raises(HTTPException) as exc:
            consume_token(db, raw, "reset")
        assert exc.value.status_code == 400


def test_action_token_for_disabled_account_is_consumed():
    raw, _ = _make_token(active=False)
    with SessionLocal() as db:
        with pytest.raises(HTTPException):
            consume_token(db, raw, "reset")
    with SessionLocal() as db:
        with pytest.raises(HTTPException):
            consume_token(db, raw, "reset")
