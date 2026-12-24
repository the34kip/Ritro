# Release 119 — ورود با QR (سبک استیم گارد) و ورود با شماره موبایل با کد در تلگرام

## چه شد
- **ورود با QR**: سایت یا لانچر یک QR یک‌بارمصرف می‌سازد (اعتبار ۱۲۰ ثانیه). کاربر با تلگرام اسکن می‌کند و ربات `@Ritro_peak_bot` مسیر `t.me/Ritro_peak_bot?start=qr_<token>` را باز می‌کند؛ اگر چت به شماره موبایل وصل باشد ورود همان‌جا تأیید می‌شود، وگرنه ربات دکمهٔ «فرستادن شماره موبایل» را می‌فرستد و بعد از تأیید شماره، ورود را تأیید می‌کند. دستگاه منتظر با `poll_secret` وضعیت را می‌پرسد و در اولین پاسخ تأییدشده، نشست را یک‌بار می‌گیرد. صفحهٔ `/login/qr?t=<token>` هم برای تأیید روی گوشی‌ای که وارد سایت شده هست.
- **ورود با شماره موبایل**: کاربر شماره را وارد می‌کند؛ اگر شماره به چت تلگرامی وصل باشد کد ۶ رقمی در همان چت می‌آید، وگرنه اگر پیامک تنظیم نشده باشد پاسخ ۴۰۹ با لینک ربات می‌دهد تا اول شماره را در ربات ثبت کند. اولین ورود، حساب ریترو را می‌سازد (بدون ایمیل و رمز) و حساب را به همان شماره و چت وصل می‌کند.
- **ربات Rust**: پردازش `/start qr_<token>` (بررسی، تأیید یا درخواست شماره)، `/start phone`، پیام اشتراک مخاطب (مخاطب فقط مال خود فرستنده پذیرفته می‌شود) و ذخیرهٔ QR در انتظار بین دو پیام ربات. درخواست‌ها با هدر `X-Bot-Token` به API می‌روند و توکن هیچ‌جا در پاسخ یا خطا نمی‌آید.

## مسیرهای جدید API
- `POST /api/auth/qr/start` → `{token, poll_secret, qr_svg, telegram_url, confirm_url, ttl_seconds, poll_interval}`
- `GET /api/auth/qr/poll?token=&secret=` → `pending | confirmed→ok | expired | cancelled | consumed` (نشست فقط یک‌بار صادر می‌شود)
- `GET /api/auth/qr/info?token=`، `POST /api/auth/qr/confirm` (با نشست گوشی)، `POST /api/auth/qr/cancel`
- مسیرهای ربات با `X-Bot-Token`: `POST /api/auth/qr/bot/info`، `/qr/bot/confirm`، `/qr/bot/cancel`، `/telegram/link`، `/telegram/status`
- `GET /api/auth/options` حالا `phone_sms`، `phone_telegram`، `qr` و `telegram_bot` را هم می‌دهد؛ ورود با تلفن و QR مستقل از سیاست «اول GitHub/Steam» هستند.

## فایل‌ها
- بک‌اند: `app/api/qr_auth.py` (جدید)، `app/api/phone_auth.py`، `app/api/auth.py`، `app/core/config.py`، `app/main.py`، `app/models/auth_links.py` (جدید)، `app/models/models.py`، `app/models/__init__.py`، `app/services/otp_flow.py`، `app/services/telegram_bridge.py` (جدید)، `app/services/qr_render.py` (جدید)، `app/services/sessions.py`، `app/qrlib/` (رندر QR آفلاین، جدید)، مهاجرت `0084_qr_and_telegram_auth.py` (جدید: جدول‌های `telegram_phone_links` و `login_qr_requests` و ستون `phone_otps.channel`).
- فرانت‌اند: `src/lib/components/AuthExtras.svelte` (جدید: فرم شماره و QR)، `src/routes/login/qr/+page.svelte` (جدید)، `src/routes/login/+page.svelte`، `src/routes/auth/+page.svelte`.
- ربات: `Bot/src/auth.rs` (جدید)، `Bot/src/bot.rs`، `Bot/src/main.rs`.
- تست: `tests/test_qr_telegram_auth.py` (جدید) و به‌روزرسانی دو تست قدیمی برای سوییچ‌های تحویل تلفن.

## استقرار
- `alembic upgrade head` (مهاجرت ۰۰۸۴)، کپی `app/` و `alembic/` در کانتینر API و ری‌استارت، بیلد فرانت‌اند. ربات Rust در اجرای بعدی `bot.yml` از `main` بیلد می‌شود.
