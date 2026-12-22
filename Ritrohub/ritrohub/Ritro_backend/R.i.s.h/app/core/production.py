"""Fail-fast checks for production-only configuration."""
from urllib.parse import urlsplit


_PLACEHOLDER_MARKERS = (
    "replace-with", "replace_with", "change-me", "change_me", "your-secret",
    "your_secret", "your-password", "your_password", "example.invalid",
)


def _configured(value) -> bool:
    text = str(value or "").strip()
    lowered = text.lower()
    return bool(text) and not any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def production_configuration_errors(config) -> list[str]:
    """Return safe-to-display configuration errors; never include secret values."""
    errors: list[str] = []

    database_url = str(getattr(config, "database_url", "") or "")
    parsed_db = urlsplit(database_url)
    if (parsed_db.scheme not in {"postgresql", "postgresql+psycopg"}
            or not parsed_db.hostname or not parsed_db.username or not parsed_db.path.strip("/")):
        errors.append("Production requires a valid PostgreSQL URL with host, user and database")

    secret = str(getattr(config, "secret_key", "") or "")
    if len(secret) < 32 or any(marker in secret.lower() for marker in ("development-only", "replace-with", "replace_with", "change-me", "your-secret")):
        errors.append("Production requires a unique SECRET_KEY of at least 32 characters")
    if not parsed_db.password or any(marker in parsed_db.password.lower() for marker in ("replace-with", "replace_with", "change-me", "your-password")):
        errors.append("Production PostgreSQL URL must contain a real database password")

    if not bool(getattr(config, "cookie_secure", False)):
        errors.append("Production requires COOKIE_SECURE=true and HTTPS")

    base_url = str(getattr(config, "public_base_url", "") or "")
    parsed_base = urlsplit(base_url)
    if (parsed_base.scheme != "https" or not parsed_base.hostname or parsed_base.username or parsed_base.password
            or parsed_base.path not in {"", "/"} or parsed_base.query or parsed_base.fragment):
        errors.append("Production PUBLIC_BASE_URL must be a clean HTTPS origin without path, query or fragment")

    # Redis is deliberately NOT a boot blocker (R1-lite7): Iranian hosts often cannot pull the
    # image, and the site must start without it. A missing/shared-less limiter is reported as a
    # warning by production_configuration_warnings() and logged at startup.

    if bool(getattr(config, "enable_docs", False)):
        errors.append("API documentation must be disabled in production")

    try:
        session_days = int(getattr(config, "session_days", 0))
        absolute_days = int(getattr(config, "session_absolute_days", session_days))
        # One-year absolute sessions are the policy (app/services/sessions.py issues from
        # SESSION_ABSOLUTE_DAYS). The live server env still carries the older SESSION_DAYS=30;
        # accept that legacy value while the absolute cap is the enforced 365 days.
        if absolute_days != 365 or session_days not in {30, 365}:
            errors.append("Production SESSION_ABSOLUTE_DAYS must be 365 and SESSION_DAYS must be 30 (legacy) or 365")
    except (TypeError, ValueError):
        errors.append("Production SESSION_ABSOLUTE_DAYS must be 365 and SESSION_DAYS must be 30 (legacy) or 365")

    if str(getattr(config, "owner_provider", "github")).lower() != "github":
        errors.append("Production owner identity must use the configured GitHub account")
    owner_id = str(getattr(config, "owner_github_id", "") or "").strip()
    if not owner_id.isdigit():
        errors.append("Production OWNER_GITHUB_ID must be a numeric GitHub account ID")
    if not str(getattr(config, "owner_github_username", "") or "").strip():
        errors.append("Production OWNER_GITHUB_USERNAME is required")

    if bool(getattr(config, "email_verification_required", False)):
        if not _configured(getattr(config, "smtp_host", "")):
            errors.append("SMTP_HOST must contain a real mail-server hostname when email verification is enabled")
        if not _configured(getattr(config, "smtp_from_email", "")):
            errors.append("SMTP_FROM_EMAIL must contain a real sender address when email verification is enabled")
        username = str(getattr(config, "smtp_username", "") or "").strip()
        password = str(getattr(config, "smtp_password", "") or "").strip()
        if bool(username) != bool(password):
            errors.append("SMTP_USERNAME and SMTP_PASSWORD must be configured together")
        if username and not _configured(username):
            errors.append("SMTP_USERNAME contains a placeholder value")
        if password and not _configured(password):
            errors.append("SMTP_PASSWORD contains a placeholder value")

    if bool(getattr(config, "github_login_enabled", False)):
        if not _configured(getattr(config, "github_client_id", "")) or not _configured(getattr(config, "github_client_secret", "")):
            errors.append("GitHub login is enabled but OAuth client credentials are missing or placeholders")

    if bool(getattr(config, "google_login_enabled", False)) and not _configured(getattr(config, "google_client_id", "")):
        errors.append("Google login is enabled but GOOGLE_CLIENT_ID is missing or a placeholder")

    if bool(getattr(config, "phone_login_enabled", False)):
        provider = str(getattr(config, "sms_provider", "console")).lower()
        if provider == "kavenegar" and (not _configured(getattr(config, "kavenegar_api_key", "")) or not _configured(getattr(config, "kavenegar_template", ""))):
            errors.append("Kavenegar phone login is enabled without real API credentials and template")
        elif provider == "smsir" and (not _configured(getattr(config, "smsir_api_key", "")) or not _configured(getattr(config, "smsir_template_id", ""))):
            errors.append("SMS.ir phone login is enabled without real API credentials and template")
        elif provider not in {"kavenegar", "smsir"}:
            errors.append("Production phone login requires a configured SMS provider")

    return errors


def production_configuration_warnings(config) -> list[str]:
    """Degradations that are safe to boot with; logged at startup, never fatal."""
    warnings: list[str] = []

    backend = str(getattr(config, "rate_limit_backend", "memory") or "memory").strip().lower()
    redis_url = str(getattr(config, "redis_url", "") or "").strip()
    parsed_redis = urlsplit(redis_url)
    if backend != "redis":
        warnings.append(
            "RATE_LIMIT_BACKEND=%s: rate limits are per API process. Run a single uvicorn worker, "
            "or set RATE_LIMIT_BACKEND=redis with a reachable REDIS_URL." % backend
        )
    elif not redis_url:
        warnings.append(
            "RATE_LIMIT_BACKEND=redis but REDIS_URL is empty: the in-process rate limiter is used instead. "
            "Run a single uvicorn worker, or point REDIS_URL at a reachable Redis."
        )
    elif parsed_redis.scheme not in {"redis", "rediss"} or not parsed_redis.hostname:
        warnings.append("REDIS_URL is not a redis:// or rediss:// URL; the in-process rate limiter is used instead.")

    if not bool(getattr(config, "email_verification_required", False)):
        warnings.append(
            "Email delivery is optional and currently unused (EMAIL_VERIFICATION_REQUIRED=false): "
            "mail-dependent endpoints answer 503 instead of failing the app."
        )
    return warnings


def validate_production_configuration(config) -> None:
    errors = production_configuration_errors(config)
    if errors:
        raise RuntimeError("Invalid production configuration: " + "; ".join(errors))
