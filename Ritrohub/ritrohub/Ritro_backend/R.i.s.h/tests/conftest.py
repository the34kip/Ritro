import pytest
from app.core.rate_limit import limiter
from app.core.config import settings


@pytest.fixture(autouse=True)
def _reset_rate_limits(monkeypatch):
    limiter._events.clear()
    # Existing API tests exercise pre-policy account flows; dedicated tests cover the OAuth-first production policy.
    monkeypatch.setattr(settings, "password_login_enabled", True)
    monkeypatch.setattr(settings, "oauth_first_login_required", False)
    yield
