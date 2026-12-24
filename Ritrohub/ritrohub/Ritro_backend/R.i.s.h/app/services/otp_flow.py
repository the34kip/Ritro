"""Database-backed one-time codes (SMS or Telegram), with cooldown, hourly cap, attempt cap and hashed storage.

A login code goes where the number can actually receive it: when the phone is linked to a
Telegram chat that started @Ritro_peak_bot (``telegram_phone_links``), the server sends the
code there with the bot token; otherwise the configured SMS provider delivers it. The
verification itself is the same and the plain code is never stored.
"""
import logging
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models import PhoneOtp, TelegramPhoneLink
from app.services import phone as ph
from app.services import telegram_bridge

log = logging.getLogger("ritro.otp")
BAD_CODE = "The code is wrong or has expired."


def allowed_prefixes() -> tuple:
    return tuple(p.strip() for p in settings.phone_allowed_prefixes.split(",") if p.strip())


def sms_ready() -> bool:
    """SMS delivery: enabled AND a real provider configured. 'console' only counts on a SQLite dev database."""
    if not settings.phone_login_enabled:
        return False
    if settings.sms_provider == "console":
        return settings.database_url.startswith("sqlite")
    if settings.sms_provider == "kavenegar":
        return bool(settings.kavenegar_api_key and settings.kavenegar_template)
    if settings.sms_provider == "smsir":
        return bool(settings.smsir_api_key and settings.smsir_template_id)
    return False


def phone_login_ready() -> bool:
    """Kept for older callers: true when SMS delivery is configured."""
    return sms_ready()


def telegram_ready(db=None) -> bool:
    """Telegram delivery: the switch is on and the bot token is configured (env or panel)."""
    return bool(settings.telegram_phone_login_enabled and telegram_bridge.bot_token(db))


def any_login_ready(db=None) -> bool:
    return sms_ready() or telegram_ready(db)


def linked_chat(db: Session, phone: str) -> TelegramPhoneLink | None:
    if db is None:
        return None
    try:
        return db.query(TelegramPhoneLink).filter(TelegramPhoneLink.phone == phone).first()
    except Exception:
        return None


def normalize_or_422(raw: str) -> str:
    try:
        return ph.normalize_phone(raw, allowed_prefixes())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e).capitalize() + ".")


def _aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def issue(db: Session, phone: str, purpose: str, user_id=None) -> str:
    """Create and deliver a code; returns the channel used ('telegram' or 'sms')."""
    now = datetime.now(timezone.utc)
    link = linked_chat(db, phone) if purpose == "login" and settings.telegram_phone_login_enabled else None
    token = telegram_bridge.bot_token(db) if link is not None else ""
    channel = "telegram" if (link is not None and token) else "sms"

    if channel == "sms" and not sms_ready():
        if purpose == "login" and telegram_ready(db):
            bot = telegram_bridge.bot_username()
            raise HTTPException(status_code=409, detail={
                "message": f"این شماره هنوز به ربات تلگرام وصل نیست. اول @{bot} را باز کن، دکمهٔ «فرستادن شماره» را بزن و بعد دوباره امتحان کن.",
                "fallback": "telegram",
                "bot_url": telegram_bridge.telegram_url("phone"),
                "channel": "none",
            })
        raise HTTPException(status_code=503, detail="Phone verification is not available right now.")

    last = db.query(PhoneOtp).filter(PhoneOtp.phone == phone).order_by(PhoneOtp.id.desc()).first()
    if last and (now - _aware(last.created_at)).total_seconds() < settings.otp_resend_seconds:
        wait = int(settings.otp_resend_seconds - (now - _aware(last.created_at)).total_seconds()) + 1
        raise HTTPException(status_code=429, detail=f"Please wait {wait} seconds before requesting another code.", headers={"Retry-After": str(wait)})
    recent = db.query(PhoneOtp).filter(PhoneOtp.phone == phone, PhoneOtp.created_at > now - timedelta(hours=1)).count()
    if recent >= settings.otp_max_per_hour:
        raise HTTPException(status_code=429, detail="Too many codes requested for this number. Try again later.", headers={"Retry-After": "3600"})
    db.query(PhoneOtp).filter(PhoneOtp.phone == phone, PhoneOtp.purpose == purpose, PhoneOtp.used_at.is_(None)).update({"used_at": now})
    code = ph.generate_code()
    row = PhoneOtp(phone=phone, purpose=purpose, user_id=user_id, channel=channel,
                   code_hash=ph.hash_code(settings.secret_key, phone, purpose, code),
                   expires_at=now + timedelta(seconds=settings.otp_ttl_seconds), created_at=now)
    db.add(row); db.commit()
    try:
        if channel == "telegram":
            text = (f"کد ورود ریترو: {code}\n"
                    f"این کد {settings.otp_ttl_seconds} ثانیه معتبره. اگه خودت درخواست ندادی، نادیده بگیر.")
            telegram_bridge.send_text(db, link.chat_id, text, token=token)
        else:
            cfg = {k: getattr(settings, k) for k in ("kavenegar_api_key", "kavenegar_template", "smsir_api_key", "smsir_template_id", "smsir_param_name")}
            ph.send_code(settings.sms_provider, phone, code, cfg, log)
    except (ph.SmsError, telegram_bridge.TelegramSendError):
        row.used_at = now; db.commit()
        log.error("code delivery failure (channel=%s)", channel)
        if channel == "telegram":
            raise HTTPException(status_code=503, detail="ارسال کد در تلگرام نشد. اول ربات را باز کن و دوباره امتحان کن.")
        raise HTTPException(status_code=503, detail="Could not send the SMS. Please try again later.")
    return channel


def verify(db: Session, phone: str, purpose: str, code: str, user_id=None) -> None:
    now = datetime.now(timezone.utc)
    q = db.query(PhoneOtp).filter(PhoneOtp.phone == phone, PhoneOtp.purpose == purpose, PhoneOtp.used_at.is_(None))
    if user_id is not None:
        q = q.filter(PhoneOtp.user_id == user_id)
    row = q.order_by(PhoneOtp.id.desc()).first()
    if not row or _aware(row.expires_at) <= now or row.attempts >= settings.otp_max_attempts:
        raise HTTPException(status_code=400, detail=BAD_CODE)
    if not ph.codes_match(row.code_hash, settings.secret_key, phone, purpose, code):
        row.attempts += 1
        if row.attempts >= settings.otp_max_attempts:
            row.used_at = now
        db.commit()
        raise HTTPException(status_code=400, detail=BAD_CODE)
    row.used_at = now
    db.commit()
