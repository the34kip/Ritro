"""Ritro API — the lite (نسخهٔ سبک) runtime.

Only what the download/discovery site needs: GitHub and Steam sign-in, the account
pages, the downloads directory with its feed, comments, hearts and views, the source
registry, the site content versions with the ad slots, support tickets and the admin
panel. The creator system, the shop/economy layer and the file-hosting pipeline were
removed in R1-lite; migration 0047 drops their tables.
"""
import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import (
    account,
    achievement_art,
    achievements,
    admin,
    auto_import,
    analytics,
    backup_admin,
    bot_files,
    bot_sync,
    auth,
    collections as collections_api,
    community,
    companies,
    download_gate,
    downloads,
    feedback,
    gate,
    github,
    github_projects,
    google,
    groups,
    import_mods,
    launcher_licenses,
    launcher_social,
    link_import,
    maintenance as maintenance_api,
    media,
    mobile_app,
    pally_ops,
    phone_auth,
    qr_auth,
    public as public_api,
    reports,
    rp_shop,
    site_content,
    sources,
    steam,
    steam_crawler,
    steam_import,
    steam_sync,
    submissions,
    support,
    tags,
    telegram_admin,
    uploads,
    visits,
)
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.production import production_configuration_warnings, validate_production_configuration
from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.models import User, SessionToken, EmailActionToken, PhoneOtp, AuditLog, AuthFlow, LoginQrRequest
from app.services import maintenance as maintenance_service
from app.services import rit_bot
from app.services.accounts import reconcile_owner_identity
from app.services.tags import DEFAULT_TAG_GRACE_HOURS, purge_unused_tags

log = logging.getLogger("ritro.api")
VERSION = "1.0.0-r1-lite"


def purge_expired() -> int:
    """Expired sessions and used/expired email tokens only grow; remove them so the database stays small."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        # Absolute (one year) and idle (90 days) expiry are both read here, plus the
        # one-time sign-in flow rows, so nothing stale survives a quiet week.
        idle_cutoff = now - timedelta(days=max(1, int(settings.session_idle_days)))
        a = (db.query(SessionToken)
               .filter((SessionToken.expires_at < now)
                       | (SessionToken.last_seen_at.is_(None) & (SessionToken.created_at < idle_cutoff))
                       | (SessionToken.last_seen_at < idle_cutoff))
               .delete(synchronize_session=False))
        e = db.query(AuthFlow).filter(AuthFlow.created_at < now - timedelta(hours=2)).delete(synchronize_session=False)
        b = db.query(EmailActionToken).filter(EmailActionToken.expires_at < now).delete(synchronize_session=False)
        c = db.query(PhoneOtp).filter(PhoneOtp.expires_at < now - timedelta(hours=2)).delete(synchronize_session=False)
        d = db.query(AuditLog).filter(AuditLog.created_at < now - timedelta(days=settings.audit_retention_days)).delete(synchronize_session=False)
        g = db.query(LoginQrRequest).filter(LoginQrRequest.expires_at < now - timedelta(hours=2)).delete(synchronize_session=False)
        db.commit()
    return a + b + c + d + e + g


def purge_unused_tag_rows() -> int:
    """Sweep tag registry rows no listing carries, keeping rows younger than the grace."""
    with SessionLocal() as db:
        removed = purge_unused_tags(db, grace_hours=DEFAULT_TAG_GRACE_HOURS)
        if removed:
            db.commit()
        else:
            db.rollback()
    if removed:
        log.info("tag sweep removed %s unused tags", removed)
    return removed


async def _purge_loop():
    while True:
        try:
            await asyncio.to_thread(purge_expired)
        except Exception:
            log.exception("purge failed")
        try:
            await asyncio.to_thread(purge_unused_tag_rows)
        except Exception:
            log.exception("tag sweep failed")
        await asyncio.sleep(6 * 3600)


def start_rit_bot():
    """Start the Telegram bot «ریت» in one background thread when a token is available (R53).

    The token is read from ``RIT_BOT_TOKEN`` / ``RIT_TELEGRAM_TOKEN`` first and, when the
    environment has none, from the token the owner saved in the panel (the same row the
    channel poster uses), so the bot the panel shows online is the bot that polls.
    ``RIT_BOT_ENABLED=0`` keeps it off without touching the token. One poller per token
    (Telegram answers 409 to a second one), which fits this server's single-worker API;
    `app.tools.run_rit_bot` runs it as its own process instead. Release 74: the poller
    deletes a leftover webhook first and the start/restart lives in ``rit_bot.start_poller``
    so the owner panel can restart it too. Nothing about the bot can stop the site.
    """
    thread = rit_bot.start_poller(logger=log)
    if thread is None:
        log.info("Rit bot is off (no token, or RIT_BOT_ENABLED=0).")
    return thread


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.environment.lower() in {"production", "prod"} or not settings.database_url.startswith("sqlite"):
        validate_production_configuration(settings)
    # Degradations that are safe to boot with (no shared Redis, mail switched off). Never fatal:
    # an Iranian host without a Redis container must still serve the site.
    for warning in production_configuration_warnings(settings):
        log.warning("deploy: %s", warning)
    if not limiter.shared_backend_configured():
        log.info("Rate limiting runs in-process (single worker).")
    # Dev convenience only; production deploy uses Alembic migrations.
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        # Owner is a server-enforced GitHub identity, never an email/browser claim.
        reconcile_owner_identity(db)
        db.commit()
    task = asyncio.create_task(_purge_loop())
    bot_thread = start_rit_bot()
    # Release 81: the Steam most-popular crawler scheduler. It does nothing while the
    # persisted switch is off (the default); it only checks and stops cleanly on exit.
    crawler_thread = steam_crawler.start_scheduler()
    try:
        yield
    finally:
        steam_crawler.stop_scheduler()
        if bot_thread is not None:
            rit_bot.request_stop()
        task.cancel()


app = FastAPI(title=settings.app_name, version=VERSION, lifespan=lifespan,
              docs_url="/docs" if settings.enable_docs else None, redoc_url=None,
              openapi_url="/openapi.json" if settings.enable_docs else None)


# Persian names for the form fields a schema refusal can point at. The panel shows the
# message as it comes, so a 422 is one Persian sentence instead of a pydantic dump.
_VALIDATION_LABELS_FA = {
    "title": "عنوان", "kind": "نوع", "summary": "خلاصه", "description": "توضیح",
    "body": "متن", "companies": "شرکت", "company_name": "شرکت", "company_id": "شرکت",
    "download_parts": "لینک‌های دانلود", "editions": "نسخه‌ها", "images": "تصاویر",
    "tags": "برچسب‌ها", "version": "نسخه", "video_url": "ویدیو", "source_ids": "سایت منبع",
    "client_ids": "کلاینت‌ها", "game_listing_id": "بازی", "pinned_related": "آیتم‌های پین‌شده",
    "status": "وضعیت", "moderation_note": "یادداشت", "file_format": "فرمت",
    "file_size_label": "حجم", "archive_password": "رمز فایل", "requirements_min": "سیستم مورد نیاز",
    "requirements_recommended": "سیستم پیشنهادی", "url": "لینک", "label": "عنوان",
    "name": "نام", "logo": "لوگو", "platform": "پلتفرم", "notes": "یادداشت",
    "size_label": "حجم", "is_default": "پیش‌فرض", "id": "شناسه", "ids": "ترتیب",
    "value": "مقدار", "email": "ایمیل", "username": "نام کاربری", "role": "نقش",
    "action": "عملیات", "password": "رمز", "token": "توکن", "phone": "شمارهٔ موبایل",
    "contributor_name": "نام معرفی‌کننده", "released_at": "تاریخ انتشار",
    "appid": "شناسهٔ استیم", "listing_id": "شناسهٔ مطلب", "force": "بازنویسی",
}


def validation_message_fa(errors) -> str:
    """One Persian sentence for a RequestValidationError (never the raw pydantic dump)."""
    messages: list[str] = []
    for error in list(errors or [])[:4]:
        loc = [str(part) for part in (error.get("loc") or ()) if part not in {"body", "query", "path", "header"}]
        key = loc[-1] if loc else ""
        label = _VALIDATION_LABELS_FA.get(key, key or "فرم")
        etype = str(error.get("type") or "")
        if etype in {"json_invalid", "json_type"}:
            messages.append("ساختار درخواست درست نیست؛ یه بار دیگه بفرست.")
            continue
        if etype == "missing":
            messages.append(f"مقدار «{label}» لازم است.")
        elif etype == "extra_forbidden":
            messages.append(f"فیلد ناشناخته در فرم: «{key or label}».")
        elif etype == "string_too_short":
            messages.append(f"«{label}» خیلی کوتاه است.")
        elif etype == "string_too_long":
            messages.append(f"«{label}» خیلی بلند است؛ کوتاه‌ترش کن.")
        elif etype in {"too_long", "list_too_long"}:
            messages.append(f"تعداد موارد «{label}» بیشتر از حد مجاز است.")
        elif etype in {"too_short", "list_too_short"}:
            messages.append(f"«{label}» نباید خالی باشد.")
        elif "url" in etype or "http" in etype:
            messages.append(f"آدرس «{label}» معتبر نیست.")
        elif etype in {"int_parsing", "int_type"}:
            messages.append(f"مقدار «{label}» باید عدد باشد.")
        elif etype in {"bool_parsing", "bool_type"}:
            messages.append(f"مقدار «{label}» باید درست یا غلط باشد.")
        elif etype in {"literal_error", "enum"}:
            messages.append(f"مقدار «{label}» مجاز نیست.")
        else:
            messages.append(f"مقدار «{label}» درست نیست؛ یه بار دیگه چکش کن.")
    seen: set[str] = set()
    unique = [item for item in messages if not (item in seen or seen.add(item))]
    return " ".join(unique) or "اطلاعات فرم کامل یا درست نیست؛ یه بار دیگه چکش کن."


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc: RequestValidationError):
    """Answer every schema refusal with a 422 whose detail is one Persian message.

    Release 50: the first failing field name rides along as ``field`` so the panel's
    forms can show the message under that exact input."""
    from fastapi.responses import JSONResponse
    errors = exc.errors()
    field = ""
    for error in errors or []:
        loc = [str(part) for part in (error.get("loc") or ()) if part not in {"body", "query", "path", "header"}]
        if loc:
            field = loc[-1]
            break
    return JSONResponse(status_code=422, content={"detail": validation_message_fa(errors), "field": field})


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.scheme == "https" or settings.cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(CORSMiddleware, allow_origins=[settings.public_base_url.rstrip("/")], allow_credentials=True, allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "Authorization"])


@app.middleware("http")
async def reject_cross_origin_mutations(request, call_next):
    """Reject browser state changes initiated by an untrusted Origin.

    SameSite=Lax is useful defense-in-depth, but same-site sibling subdomains can
    still send cookies. Native clients that omit Origin remain supported.
    """
    if request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        origin = request.headers.get("origin")
        from fastapi.responses import JSONResponse
        if origin:
            from urllib.parse import urlsplit
            try:
                expected = urlsplit(settings.public_base_url)
                supplied = urlsplit(origin)

                def normalized_origin(parsed):
                    scheme = parsed.scheme.lower()
                    if scheme not in {"http", "https"} or not parsed.hostname:
                        return None
                    port = parsed.port
                    if port is None:
                        port = 443 if scheme == "https" else 80
                    return scheme, parsed.hostname.lower(), port

                expected_origin = normalized_origin(expected)
                supplied_origin = normalized_origin(supplied)
                invalid_origin_parts = (
                    supplied.username or supplied.password or supplied.path not in {"", "/"}
                    or supplied.query or supplied.fragment
                )
            except ValueError:
                expected_origin = supplied_origin = None
                invalid_origin_parts = True
            if not expected_origin or supplied_origin != expected_origin or invalid_origin_parts:
                return JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
        else:
            # Browsers attach Fetch Metadata to cross-site requests even in cases
            # where Origin is omitted. Keep header-less native clients supported.
            fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
            if fetch_site and fetch_site != "same-origin":
                return JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def maintenance_gate(request, call_next):
    """Release 118: while maintenance mode is on, public visitors get 503.

    Always open: the health probe, the maintenance status the SvelteKit gate reads, the
    Pally ops endpoint (pally toggles the switch through it), and the sign-in routes so an
    admin can still log in. An admin session, the bypass cookie/header/key or a loopback
    request with a localhost Host passes through; everyone else is refused.
    """
    path = request.url.path
    if (request.method == "OPTIONS"
            or path in {"/api/health", "/api/maintenance/status", "/api/pally/ops"}
            or path.startswith("/api/auth/") or path.startswith("/api/steam")
            or path.startswith("/api/launcher/licenses/")):
        return await call_next(request)
    try:
        with SessionLocal() as db:
            if not maintenance_service.is_enabled(db):
                return await call_next(request)
            bypass = maintenance_service.has_bypass(db, request) or maintenance_service.is_local_request(request)
    except Exception:
        log.exception("maintenance gate check failed; letting the request through")
        return await call_next(request)
    if bypass:
        return await call_next(request)
    from fastapi.responses import JSONResponse, PlainTextResponse
    headers = {"Retry-After": "3600", "Cache-Control": "no-store"}
    if path.startswith("/api/"):
        return JSONResponse({"detail": "سایت موقتاً در حال تعمیر است؛ به‌زودی برمی‌گردیم."},
                            status_code=503, headers=headers)
    return PlainTextResponse("سایت موقتاً در حال تعمیر است.", status_code=503, headers=headers)


app.include_router(auth.router)
app.include_router(steam.router)
app.include_router(steam_import.router)
app.include_router(steam_sync.router)
app.include_router(steam_crawler.router)
app.include_router(auto_import.router)
app.include_router(groups.router)
app.include_router(groups.admin_router)
app.include_router(gate.router)
app.include_router(link_import.router)
app.include_router(github.router)
app.include_router(github_projects.router)
app.include_router(google.router)
app.include_router(phone_auth.router)
app.include_router(qr_auth.router)
app.include_router(account.router)
app.include_router(achievements.router)
app.include_router(achievement_art.router)
app.include_router(community.router)
app.include_router(submissions.router)
app.include_router(uploads.router)
app.include_router(collections_api.router)
app.include_router(public_api.router)
app.include_router(downloads.router)
app.include_router(download_gate.router)
app.include_router(downloads.share_router)
app.include_router(import_mods.router)
app.include_router(companies.router)
app.include_router(tags.router)
app.include_router(reports.router)
app.include_router(feedback.router)
app.include_router(sources.router)
app.include_router(site_content.router)
app.include_router(media.router)
app.include_router(maintenance_api.router)
app.include_router(support.router)
app.include_router(admin.router)
app.include_router(analytics.router)
app.include_router(visits.router)
app.include_router(telegram_admin.router)
app.include_router(bot_sync.router)
app.include_router(bot_files.router)
app.include_router(backup_admin.router)
app.include_router(pally_ops.router)
try:
    app.include_router(launcher_social.router)
except Exception:  # optional launcher API must never break the site
    pass
try:
    app.include_router(launcher_licenses.router)
except Exception:  # optional launcher API must never break the site
    pass

# Ritro Point (RP) shop and Ritro Mobile bootstrap (owner 2026-12-24/25).
# These were written but never mounted, so /api/shop/items and /api/shop/refund-policy
# answered 404 on the live site. Include them like the launcher routers: a failure in
# an optional module must never take the whole site down.
try:
    app.include_router(rp_shop.router)
    app.include_router(rp_shop.admin_router)
except Exception:
    log.warning("shop API router failed to load", exc_info=True)

try:
    app.include_router(mobile_app.router)
except Exception:
    log.warning("mobile API router failed to load", exc_info=True)


@app.get("/api")
def api_root():
    return {"name": "Ritro API", "edition": "lite", "version": VERSION, "docs": "/docs" if settings.enable_docs else None}


@app.get("/api/health")
def health():
    """Liveness probe used by the container healthcheck and the deploy smoke test."""
    return {"status": "ok", "service": "ritro-api", "version": VERSION}


# The public website is served by the SvelteKit SSR service.
# FastAPI only serves the API and public /data assets required by the website.
# Release 48: the folder is created before the mount instead of being checked once at
# import time, so /data/uploads (brand logo, trust badge, listing images, gallery, ads)
# answers even on a fresh host where the folder had not been made yet when the API booted.
class _GuardedDataStaticFiles(StaticFiles):
    """StaticFiles for /data that refuses the hosted download folder (release 77).

    Files under data/downloads are only ever served through GET /api/download/<token>,
    after the session and signed-token checks; a direct /data/downloads/<name> request
    must not hand the raw file out, so it is a 404 here whichever proxy sent it.
    """

    async def get_response(self, path, scope):
        clean = str(path or "").lstrip("/")
        if clean.split("/", 1)[0].lower() in {"downloads", "quarantine"}:
            from starlette.responses import Response
            return Response("Not found", status_code=404)
        return await super().get_response(path, scope)


root = Path(os.getenv("FRONTEND_DIR") or "/app/site").resolve()
data_root = root / "data"
try:
    data_root.mkdir(parents=True, exist_ok=True)
except OSError:
    log.warning("data folder could not be created at %s", data_root)
if data_root.exists():
    app.mount("/data", _GuardedDataStaticFiles(directory=data_root), name="data")
