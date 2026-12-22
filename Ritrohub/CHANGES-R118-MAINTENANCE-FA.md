# Release 118 — حالت تعمیر (maintenance mode)

## چه شد
- سایت و API در حالت تعمیر برای بازدیدکنندهٔ عمومی بسته می‌شوند: هر مسیر صفحه با کد 503 و صفحهٔ «در حال تعمیر» جواب می‌گیرد، و درخواست‌های عمومی `/api/*` هم 503 با پیام فارسی برمی‌گردانند.
- صفحهٔ تعمیر: پس‌زمینهٔ مشکی، گوشه‌های صاف، رنگ تاکیدی `#EAEAEA`، تصویر گربهٔ فرستاده‌شده در وسط و متن دقیق «داریم سایت و لانچر رو درست میکنیم برای اینکه صفحه خراب نبینی فعلا سایت دید عموم پنهانه» زیر آن با فونت پیکسلی سایت (Sorena).
- عبور از حالت تعمیر برای: مدیر واردشده با کوکی نشست (`ritro_session` با نقش admin/owner)، کوکی یا لینک bypass (`?maint_key=<key>` یا هدر `X-Maintenance-Key`)، و درخواست‌های loopback با Host لوکال‌هاست.
- سوییچ: ردیف `maintenance_mode` در جدول `app_settings` («on»/«off»)، یا متغیر محیطی `MAINTENANCE_MODE=on|off` که روی دیتابیس اولویت دارد.

## مسیرهای جدید
- `GET /api/maintenance/status` — وضعیت عمومی: `maintenance` و `bypass`؛ برای مدیر `bypass_key` را هم برمی‌گرداند.
- `GET/POST /api/admin/maintenance` — خواندن/تغییر وضعیت با نشست مدیر (`{"enabled": true|false}`)، در audit log ثبت می‌شود.
- اسکریپت ops: `scripts/maintenance_toggle.py` داخل کانتینر API (`status|on|off --json`)، قابل اجرا از manage.yml با task=`shell` و arg مثل `docker exec ritro1-api-1 python /app/scripts/maintenance_toggle.py off --json`.

## فایل‌ها
- بک‌اند: `app/services/maintenance.py` (جدید)، `app/api/maintenance.py` (جدید)، `app/main.py` (میان‌افزار + روتر)، و `scripts/maintenance_toggle.py` (جدید).
- فرانت‌اند: `src/lib/server/maintenance.ts` (صفحهٔ HTML، جدید)، `src/hooks.server.ts` (گیت تعمیر)، `static/assets/maintenance-cat.webp` (جدید).

## سوییچ سریع
- باز کردن: manage.yml با task=`shell` و arg=`docker exec ritro1-api-1 python /app/scripts/maintenance_toggle.py off --json` (برای بستن `on`)؛ یا `POST /api/admin/maintenance` با `{"enabled": false}` با نشست مدیر؛ یا متغیر محیطی `MAINTENANCE_MODE=on/off` روی کانتینر API.
- لینک/کوکی bypass: `https://ritrohub.ir/?maint_key=<bypass_key>` (کلید از خروجی `maintenance_toggle.py status`).
