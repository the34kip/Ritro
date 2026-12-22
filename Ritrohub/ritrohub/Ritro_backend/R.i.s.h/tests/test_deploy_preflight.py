from deploy_preflight import check_config


def base_config():
    return {
        "ENVIRONMENT": "production",
        "SECRET_KEY": "a" * 48,
        "POSTGRES_PASSWORD": "b" * 32,
        "PUBLIC_BASE_URL": "https://ritrohub.ir",
        "COOKIE_SECURE": "true",
        "RATE_LIMIT_BACKEND": "redis",
        "REDIS_URL": "redis://redis:6379/0",
        "ENABLE_DOCS": "false",
        "EMAIL_VERIFICATION_REQUIRED": "false",
        "GOOGLE_LOGIN_ENABLED": "false",
        "STEAM_LOGIN_ENABLED": "false",
        "OWNER_PROVIDER": "github",
        "OWNER_GITHUB_ID": "220894699",
        "OWNER_GITHUB_USERNAME": "ritro-owner",
        "DOWNLOAD_STORAGE_MODE": "local",
    }


def test_preflight_passes_clean_minimal_production_config(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SECRET_KEY=x", encoding="utf-8")
    env.chmod(0o600)
    errors, warnings = check_config(base_config(), env)
    assert errors == []
    assert any("local" in warning for warning in warnings)


def test_preflight_rejects_placeholder_secret_and_insecure_cookies(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["SECRET_KEY"] = "replace-with-a-long-random-secret-at-least-32-characters"
    config["COOKIE_SECURE"] = "false"
    errors, _ = check_config(config, env)
    assert any("SECRET_KEY" in error for error in errors)
    assert any("COOKIE_SECURE" in error for error in errors)


def test_preflight_requires_google_client_id_when_enabled(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["GOOGLE_LOGIN_ENABLED"] = "true"
    errors, _ = check_config(config, env)
    assert any("GOOGLE_CLIENT_ID" in error for error in errors)


def test_preflight_checks_remote_storage_configuration(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config.update({"DOWNLOAD_STORAGE_MODE": "remote", "DOWNLOAD_BASE_URL": "http://downloads.example.net"})
    errors, _ = check_config(config, env)
    assert any("DOWNLOAD_BASE_URL" in error for error in errors)
    assert any("STORAGE_SSH_HOST" in error for error in errors)


def test_preflight_requires_session_days_to_match_persistent_cookie_policy(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["SESSION_DAYS"] = "14"
    errors, _ = check_config(config, env)
    assert any("SESSION_DAYS must be 30" in error for error in errors)


def test_preflight_accepts_thirty_day_persistent_sessions(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["SESSION_DAYS"] = "30"
    errors, _ = check_config(config, env)
    assert errors == []


def test_preflight_requires_numeric_github_owner_identity(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["OWNER_GITHUB_ID"] = "not-a-numeric-id"
    errors, _ = check_config(config, env)
    assert any("OWNER_GITHUB_ID" in error for error in errors)


def test_preflight_warns_but_passes_without_redis(tmp_path):
    # R1-lite7: Iranian hosts may have no Redis at all; that is a warning, not a blocker.
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["RATE_LIMIT_BACKEND"] = "memory"
    config["REDIS_URL"] = ""
    errors, warnings = check_config(config, env)
    assert errors == []
    assert any("RATE_LIMIT_BACKEND" in warning for warning in warnings)


def test_preflight_warns_on_unusable_redis_url(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["RATE_LIMIT_BACKEND"] = "redis"
    config["REDIS_URL"] = "http://redis:6379"
    errors, warnings = check_config(config, env)
    assert errors == []
    assert any("REDIS_URL" in warning for warning in warnings)


def test_preflight_requires_complete_github_credentials_when_enabled(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["GITHUB_LOGIN_ENABLED"] = "true"
    config["GITHUB_CLIENT_ID"] = "client-id"
    errors, _ = check_config(config, env)
    assert any("GitHub OAuth credentials" in error for error in errors)


def test_preflight_rejects_console_sms_provider_in_production(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["PHONE_LOGIN_ENABLED"] = "true"
    errors, _ = check_config(config, env)
    assert any("production SMS provider" in error for error in errors)


def test_preflight_rejects_public_base_url_with_path(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["PUBLIC_BASE_URL"] = "https://ritro.example.net/site"
    errors, _ = check_config(config, env)
    assert any("without path" in error for error in errors)


def test_preflight_rejects_compose_unsafe_database_password(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o600)
    config = base_config()
    config["POSTGRES_PASSWORD"] = "password-with-@-and-colon-123456"
    errors, _ = check_config(config, env)
    assert any("URL-safe characters" in error for error in errors)


def test_preflight_rejects_world_readable_environment_file(tmp_path):
    env = tmp_path / ".env"
    env.touch(mode=0o644)
    errors, _ = check_config(base_config(), env)
    assert any("permissions are too open" in error for error in errors)
