from types import SimpleNamespace

from app.core.production import (
    production_configuration_errors,
    production_configuration_warnings,
    validate_production_configuration,
)


def valid_config(**overrides):
    values = {
        "database_url": "postgresql+psycopg://ritro:secret@db:5432/ritro",
        "session_days": 365,
        "session_absolute_days": 365,
        "secret_key": "a" * 48,
        "cookie_secure": True,
        "public_base_url": "https://ritrohub.ir",
        "rate_limit_backend": "redis",
        "redis_url": "redis://redis:6379/0",
        "enable_docs": False,
        "owner_provider": "github",
        "owner_github_id": "220894699",
        "owner_github_username": "ritro-owner",
        "email_verification_required": True,
        "smtp_host": "smtp.ritrohub.ir",
        "smtp_from_email": "noreply@ritrohub.ir",
        "smtp_username": "smtp-user",
        "smtp_password": "smtp-password",
        "github_login_enabled": True,
        "github_client_id": "github-client",
        "github_client_secret": "github-secret",
        "google_login_enabled": False,
        "google_client_id": "",
        "phone_login_enabled": False,
        "sms_provider": "console",
        "kavenegar_api_key": "",
        "smsir_api_key": "",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_valid_production_configuration_passes():
    validate_production_configuration(valid_config())


def test_production_rejects_sqlite_and_default_secret():
    errors = production_configuration_errors(valid_config(
        database_url="sqlite:///./ritro-dev.db",
        secret_key="development-only-change-me-please-000000000000",
    ))
    assert any("PostgreSQL" in error for error in errors)
    assert any("SECRET_KEY" in error for error in errors)


def test_production_requires_secure_cookies_but_not_redis():
    # R1-lite7: Redis is optional, so an in-process limiter must not block boot; cookies still must be secure.
    errors = production_configuration_errors(valid_config(
        rate_limit_backend="memory", redis_url="", cookie_secure=False,
    ))
    assert not any("RATE_LIMIT_BACKEND" in error for error in errors)
    assert not any("REDIS_URL" in error for error in errors)
    assert any("COOKIE_SECURE" in error for error in errors)


def test_production_without_redis_boots_with_a_warning():
    warnings = production_configuration_warnings(valid_config(rate_limit_backend="memory", redis_url=""))
    assert any("RATE_LIMIT_BACKEND" in warning for warning in warnings)
    validate_production_configuration(valid_config(rate_limit_backend="memory", redis_url=""))


def test_production_redis_backend_with_empty_url_warns_and_boots():
    config = valid_config(rate_limit_backend="redis", redis_url="")
    validate_production_configuration(config)
    assert any("REDIS_URL is empty" in warning for warning in production_configuration_warnings(config))


def test_production_requires_mail_and_provider_credentials():
    errors = production_configuration_errors(valid_config(
        smtp_host="", github_client_secret="", google_login_enabled=True,
        google_client_id="", phone_login_enabled=True,
    ))
    assert any("SMTP_HOST" in error for error in errors)
    assert any("GitHub login" in error for error in errors)
    assert any("Google login" in error for error in errors)
    assert any("SMS provider" in error for error in errors)


def test_production_rejects_docs_and_partial_smtp_auth():
    errors = production_configuration_errors(valid_config(enable_docs=True, smtp_password=""))
    assert any("documentation" in error for error in errors)
    assert any("configured together" in error for error in errors)


def test_production_requires_numeric_github_owner_identity():
    errors = production_configuration_errors(valid_config(owner_github_id="not-numeric"))
    assert any("OWNER_GITHUB_ID" in error for error in errors)


def test_explicit_production_mode_cannot_use_sqlite():
    config = valid_config(database_url="sqlite:///./ritro-dev.db")
    errors = production_configuration_errors(config)
    assert any("PostgreSQL" in error for error in errors)


def test_application_startup_refuses_sqlite_when_environment_is_production(monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.config import settings
    from app.main import app
    import pytest

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "database_url", "sqlite:///./ritro-dev.db")
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        with TestClient(app):
            pass


def test_production_requires_origin_only_public_url_and_365_day_sessions():
    errors = production_configuration_errors(valid_config(
        public_base_url="https://ritrohub.ir/subpath", session_days=14,
    ))
    assert any("HTTPS origin" in error for error in errors)
    assert any("SESSION_ABSOLUTE_DAYS must be 365" in error for error in errors)


def test_production_accepts_legacy_30_day_setting_with_one_year_absolute_sessions():
    errors = production_configuration_errors(valid_config(session_days=30, session_absolute_days=365))
    assert not any("SESSION" in error for error in errors)


def test_production_rejects_incomplete_postgres_url():
    errors = production_configuration_errors(valid_config(database_url="postgresql+psycopg://"))
    assert any("valid PostgreSQL URL" in error for error in errors)


def test_production_rejects_placeholder_secret_and_database_password():
    errors = production_configuration_errors(valid_config(
        secret_key="REPLACE_WITH_RANDOM_SECRET_AT_LEAST_32_CHARACTERS",
        database_url="postgresql+psycopg://ritro:REPLACE_WITH_PASSWORD@db:5432/ritro",
    ))
    assert any("SECRET_KEY" in error for error in errors)
    assert any("database password" in error for error in errors)


def test_production_rejects_placeholder_smtp_and_oauth_values():
    errors = production_configuration_errors(valid_config(
        smtp_host="REPLACE_WITH_REAL_SMTP_HOST",
        github_client_id="REPLACE_WITH_GITHUB_CLIENT_ID",
        google_login_enabled=True,
        google_client_id="REPLACE_WITH_GOOGLE_CLIENT_ID",
    ))
    assert any("SMTP_HOST" in error for error in errors)
    assert any("GitHub login" in error for error in errors)
    assert any("Google login" in error for error in errors)


def test_production_rejects_placeholder_sms_credentials_and_template():
    errors = production_configuration_errors(valid_config(
        phone_login_enabled=True,
        sms_provider="kavenegar",
        kavenegar_api_key="REPLACE_WITH_KAVENEGAR_KEY",
        kavenegar_template="REPLACE_WITH_TEMPLATE",
    ))
    assert any("Kavenegar" in error for error in errors)
