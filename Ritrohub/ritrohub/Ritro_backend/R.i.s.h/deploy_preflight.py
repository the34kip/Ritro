#!/usr/bin/env python3
"""Safe, read-only deployment configuration checks for Ritro HUB.

Usage: python deploy_preflight.py [path-to-env]
The report never prints secret values.
"""
from __future__ import annotations
import sys
import re
import stat
from pathlib import Path
from urllib.parse import urlsplit

PLACEHOLDERS = ("replace-with-", "replace_with", "change-me", "your-secret", "example.com", "example.org", "example.net", "example.test")


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def check_config(values: dict[str, str], env_path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    def required(key: str) -> str:
        value = values.get(key, "").strip()
        if not value:
            errors.append(f"{key} is missing")
        elif any(marker in value.lower() for marker in PLACEHOLDERS):
            errors.append(f"{key} still contains a placeholder")
        return value

    if values.get("ENVIRONMENT", "").lower() not in {"production", "prod"}:
        errors.append("ENVIRONMENT must be production for a release deployment")

    secret = required("SECRET_KEY")
    if secret and len(secret) < 32:
        errors.append("SECRET_KEY must be at least 32 characters")
    db_password = required("POSTGRES_PASSWORD")
    if db_password and len(db_password) < 20:
        errors.append("POSTGRES_PASSWORD should be at least 20 characters")
    if db_password and not re.fullmatch(r"[A-Za-z0-9_-]+", db_password):
        errors.append("POSTGRES_PASSWORD must use URL-safe characters (A-Z, a-z, 0-9, _ or -) because Compose embeds it in DATABASE_URL")

    base = required("PUBLIC_BASE_URL")
    if base:
        parsed = urlsplit(base)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            errors.append("PUBLIC_BASE_URL must be a clean HTTPS origin without path, query or fragment")

    if values.get("COOKIE_SECURE", "true").lower() != "true":
        errors.append("COOKIE_SECURE must be true for production")
    # Redis is optional (R1-lite7): an Iranian host without a Redis container must still pass.
    backend = values.get("RATE_LIMIT_BACKEND", "memory").strip().lower() or "memory"
    redis_url = values.get("REDIS_URL", "").strip()
    redis = urlsplit(redis_url)
    if backend != "redis":
        warnings.append(f"RATE_LIMIT_BACKEND={backend}: rate limits are per API process; run ONE uvicorn worker")
    elif not redis_url:
        warnings.append("RATE_LIMIT_BACKEND=redis but REDIS_URL is empty; the in-process limiter is used (one worker)")
    elif redis.scheme not in {"redis", "rediss"} or not redis.hostname:
        warnings.append("REDIS_URL is not a redis:// or rediss:// URL; the in-process limiter is used instead")
    if values.get("TZ", "").strip() != "Asia/Tehran":
        warnings.append("TZ should be Asia/Tehran so logs and server-side dates match the site's Persian dates")
    registry = values.get("IMAGE_REGISTRY", "").strip()
    if registry and "." not in registry.split("/")[0] and ":" not in registry and registry != "localhost":
        warnings.append("IMAGE_REGISTRY should be a registry host such as docker.ir (empty means docker.io)")
    try:
        session_days = int(values.get("SESSION_DAYS", "30"))
        if session_days != 30:
            errors.append("SESSION_DAYS must be 30 to match the persistent-session cookie policy")
    except ValueError:
        errors.append("SESSION_DAYS must be an integer (30)")
    if values.get("ENABLE_DOCS", "false").lower() == "true":
        warnings.append("ENABLE_DOCS=true exposes API documentation; disable it for production unless intentionally needed")
    if values.get("EMAIL_VERIFICATION_REQUIRED", "true").lower() == "true":
        for key in ("SMTP_HOST", "SMTP_FROM_EMAIL"):
            if not values.get(key, "").strip() or any(m in values.get(key, "").lower() for m in PLACEHOLDERS):
                errors.append(f"{key} must be configured while email verification is required")
        if not values.get("SMTP_USERNAME", "").strip() or not values.get("SMTP_PASSWORD", "").strip():
            warnings.append("SMTP credentials are blank; verify whether the selected mail relay supports this")
    if values.get("GOOGLE_LOGIN_ENABLED", "false").lower() == "true" and not values.get("GOOGLE_CLIENT_ID", "").strip():
        errors.append("GOOGLE_LOGIN_ENABLED=true but GOOGLE_CLIENT_ID is empty")
    if values.get("GITHUB_LOGIN_ENABLED", "false").lower() == "true":
        if not values.get("GITHUB_CLIENT_ID", "").strip() or not values.get("GITHUB_CLIENT_SECRET", "").strip():
            errors.append("GITHUB_LOGIN_ENABLED=true but GitHub OAuth credentials are incomplete")
    if bool(values.get("SMTP_USERNAME", "").strip()) != bool(values.get("SMTP_PASSWORD", "").strip()):
        errors.append("SMTP_USERNAME and SMTP_PASSWORD must be configured together")
    if values.get("PHONE_LOGIN_ENABLED", "false").lower() == "true":
        provider = values.get("SMS_PROVIDER", "console").lower()
        if provider == "kavenegar" and not values.get("KAVENEGAR_API_KEY", "").strip():
            errors.append("KAVENEGAR_API_KEY is required for Kavenegar phone login")
        elif provider == "smsir" and not values.get("SMSIR_API_KEY", "").strip():
            errors.append("SMSIR_API_KEY is required for SMS.ir phone login")
        elif provider not in {"kavenegar", "smsir"}:
            errors.append("PHONE_LOGIN_ENABLED requires a production SMS provider")
    if values.get("STEAM_LOGIN_ENABLED", "false").lower() == "true" and not values.get("STEAM_API_KEY", "").strip():
        warnings.append("Steam profile enrichment is enabled but STEAM_API_KEY is empty")

    if values.get("OWNER_PROVIDER", "github").lower() != "github":
        errors.append("OWNER_PROVIDER must be github; Ritro owner identity is GitHub-ID-bound")
    owner_github_id = values.get("OWNER_GITHUB_ID", "").strip()
    if not owner_github_id.isdigit():
        errors.append("OWNER_GITHUB_ID must be the numeric ID of the authorized GitHub owner")
    if not values.get("OWNER_GITHUB_USERNAME", "").strip():
        errors.append("OWNER_GITHUB_USERNAME must be configured for owner identity checks")

    mode = values.get("DOWNLOAD_STORAGE_MODE", "local").lower()
    if mode not in {"local", "remote"}:
        errors.append("DOWNLOAD_STORAGE_MODE must be local or remote")
    elif mode == "remote":
        for key in ("DOWNLOAD_BASE_URL", "STORAGE_SSH_HOST", "STORAGE_SSH_USER", "STORAGE_SSH_KEY_FILE", "STORAGE_KNOWN_HOSTS_FILE", "STORAGE_REMOTE_ROOT"):
            if not values.get(key, "").strip():
                errors.append(f"{key} is required in remote storage mode")
        dl = urlsplit(values.get("DOWNLOAD_BASE_URL", ""))
        if dl.scheme != "https" or not dl.hostname:
            errors.append("DOWNLOAD_BASE_URL must use HTTPS in remote mode")
        for key in ("STORAGE_SSH_KEY_FILE", "STORAGE_KNOWN_HOSTS_FILE"):
            p = Path(values.get(key, ""))
            if p.is_absolute() and not p.exists():
                warnings.append(f"{key} points to a file not present on this machine (expected if checking before deployment)")
        if values.get("STORAGE_DELETE_LOCAL_AFTER_VERIFIED", "false").lower() != "true":
            warnings.append("STORAGE_DELETE_LOCAL_AFTER_VERIFIED is not true; staged files may consume the small VPS disk")
    elif mode == "local":
        warnings.append("Download storage is local; confirm disk capacity and backups before launch")

    if not env_path.exists():
        errors.append("environment file does not exist")
    else:
        try:
            mode = stat.S_IMODE(env_path.stat().st_mode)
            if mode & 0o077:
                errors.append("environment file permissions are too open; use chmod 600")
        except OSError:
            errors.append("could not inspect environment file permissions")
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    path = Path(argv[0]) if argv else Path(__file__).with_name(".env")
    if not path.is_file():
        print(f"FAIL: environment file not found: {path}")
        print("Copy .env.example to .env and fill it in before running this check.")
        return 2
    try:
        values = read_env(path)
    except OSError as exc:
        print(f"FAIL: could not read environment file ({exc.__class__.__name__})")
        return 2
    errors, warnings = check_config(values, path)
    print(f"Ritro HUB deployment preflight: {path}")
    for warning in warnings:
        print(f"WARN: {warning}")
    for error in errors:
        print(f"FAIL: {error}")
    if errors:
        print(f"\nNOT READY: {len(errors)} error(s), {len(warnings)} warning(s). Secret values were not printed.")
        return 1
    print(f"\nCONFIG CHECK PASSED: {len(warnings)} warning(s). This checks configuration only; it does not test network, TLS, database, SMTP, or remote storage connectivity.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
