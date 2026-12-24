from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Ritro API"
    environment: str = "development"  # development | test | staging | production
    secret_key: str = "development-only-change-me-please-000000000000"
    database_url: str = "sqlite:///./ritro-dev.db"
    # Redis is optional: with RATE_LIMIT_BACKEND=redis and a reachable REDIS_URL the rate
    # limits are shared across API processes; with an empty REDIS_URL (or Redis down) the
    # in-process limiter takes over and a warning is logged. The Docker compose file keeps
    # Redis behind an opt-in profile for hosts that cannot pull the image.
    rate_limit_backend: str = "memory"
    redis_url: str = ""
    # Sessions are per device and bounded in time (R1-lite18):
    # * absolute — a session never lives longer than this, whatever happens;
    # * idle — a device unused this long signs itself out; any visit restarts the clock;
    # * device_limit — active devices per account; signing in beyond it revokes the oldest.
    # The owner chose the calm defaults (R1-lite21): one year absolute, 120 days of real
    # silence, 10 devices.
    session_days: int = 365                 # kept as the name older code reads: now the absolute cap
    session_absolute_days: int = 365
    session_idle_days: int = 120
    session_device_limit: int = 10
    cookie_secure: bool = False
    public_base_url: str = "https://ritrohub.ir"
    # Primary owner identity is derived only from the verified GitHub OAuth numeric ID.
    owner_provider: str = "github"
    owner_github_username: str = "the34kip"
    owner_github_id: str = "220894699"
    email_verification_required: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_starttls: bool = True
    token_expiry_minutes: int = 30
    # Interactive API docs (/docs) are off in production unless explicitly enabled.
    enable_docs: bool = False

    # --- Download delivery (release 77) ---
    # local  = files under FRONTEND_DIR/data/downloads are streamed by this API.
    # remote = files live on a separate download server; DOWNLOAD_BASE_URL must be set.
    download_storage_mode: str = "local"
    # Base URL of that separate download server (e.g. https://box.ritrohub.ir). Release
    # 78: the signed path scheme is <base>/Download/<Kind>/<game-or-title-slug>/<version-or-
    # filename>, built by the single helper app.services.download_gate.storage_public_path.
    # Empty means the API streams the local files itself.
    download_base_url: str = ""
    # Optional separate key for download URL signatures; empty uses SECRET_KEY.
    download_signing_key: str = ""
    # Lifetime of a signed download link, in seconds (short-lived by design).
    download_token_ttl_seconds: int = 300
    # Release 108: when DOWNLOAD_STORAGE_MODE=remote and DOWNLOAD_BASE_URL is set, Steam
    # poster/header/logo art is uploaded here as WebP under Images/steam/<appid>/... . The
    # upload target defaults to DOWNLOAD_BASE_URL; DOWNLOAD_UPLOAD_TOKEN is sent as a
    # Bearer token when set. Any upload failure falls back to the Steam link.
    download_upload_url: str = ""
    download_upload_token: str = ""

    # --- Upload security scan (release 108) ---
    # A file a signed-in visitor uploads for a submission is written to the quarantine
    # folder first and only scanned there. Empty means FRONTEND_DIR/quarantine, which is
    # never inside the public /data mount. A clean file is copied to FRONTEND_DIR/data/
    # downloads at approval; a suspicious or infected one never leaves quarantine.
    upload_quarantine_dir: str = ""
    # Largest accepted upload in bytes (512 MB by default). The streamed body is cut off
    # as soon as it crosses this cap.
    upload_max_bytes: int = 512 * 1024 * 1024
    # Optional VirusTotal hash lookup for uploads. Empty disables the network lookup; a
    # positive report marks the upload infected. ClamAV is used whenever clamscan exists.
    virustotal_api_key: str = ""
    # Optional GitHub token for the repo metadata lookup (public repos work without one,
    # a token only raises the hourly limit).
    github_api_token: str = ""


    # --- Steam, phone login, roles ---
    steam_login_enabled: bool = True
    steam_api_key: str = ""                 # optional but needed for avatar/persona name: https://steamcommunity.com/dev/apikey
    # Sign in with Google (Google Identity Services, ID-token flow). Create an OAuth *Web* client in Google Cloud
    # Console and add your site as an Authorized JavaScript origin. No client secret and no redirect URI are needed.
    google_login_enabled: bool = False
    # Password login is available only after the required first GitHub/Steam authentication.
    # R1-lite: the public site signs in with GitHub or Steam only; password login stays behind this flag.
    password_login_enabled: bool = False
    # New accounts must establish identity with GitHub or Steam before password access is allowed.
    oauth_first_login_required: bool = True
    github_login_enabled: bool = True
    github_client_id: str = ""
    github_client_secret: str = ""
    google_client_id: str = ""              # looks like 123456789-abc.apps.googleusercontent.com (public value)
    phone_login_enabled: bool = False       # turn on only after an SMS provider is configured
    sms_provider: str = "console"           # console (dev only) | kavenegar | smsir
    phone_allowed_prefixes: str = "+98"     # comma separated country codes accepted
    kavenegar_api_key: str = ""
    kavenegar_template: str = ""            # a "verify lookup" template that uses %token
    smsir_api_key: str = ""
    smsir_template_id: str = ""
    smsir_param_name: str = "CODE"
    otp_ttl_seconds: int = 120
    otp_resend_seconds: int = 60
    otp_max_attempts: int = 5
    otp_max_per_hour: int = 5
    # --- QR sign-in and Telegram-delivered phone login (owner, 24 Dec) ---
    # The bot that confirms QR sign-ins and receives phone numbers (contact share).
    telegram_bot_username: str = "Ritro_peak_bot"
    # When the bot token is configured (env RIT_BOT_TOKEN or the panel row), a phone number
    # linked to a Telegram chat gets its 6-digit login code inside @Ritro_peak_bot even if
    # SMS is off. Set false to keep phone login strictly SMS.
    telegram_phone_login_enabled: bool = True
    # Steam-Guard-style QR login: how long a QR stays valid and how often the page polls.
    qr_login_ttl_seconds: int = 120
    qr_poll_interval_seconds: int = 2
    audit_retention_days: int = 180

    # --- EOS game service (launcher social read-only access, service-to-service) ---
    # When set, GET /api/launcher/service/* accepts this token as
    # ``Authorization: Bearer <token>`` or ``X-Service-Token: <token>``. Empty disables
    # those endpoints (503). Ordinary launcher user tokens never open them.
    eos_service_token: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
