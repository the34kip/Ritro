# Ritro Frontend — SvelteKit

این پوشه، رابط جدید Ritro با SvelteKit و Svelte 5 است. بک‌اند اصلی در `../backend` باقی می‌ماند و APIهای Stage 60 حذف یا بازنویسی نشده‌اند.

## پیش‌نیازها

- Node.js 20.19+ یا ترجیحاً 22 LTS
- npm 10+
- Python 3.11+ برای اجرای API
- PostgreSQL برای محیط پایدار؛ SQLite فقط برای توسعه و تست محلی

## اجرای توسعه

ترمینال اول:

```bash
cd backend
python -m pip install -e '.[test]'
uvicorn app.main:app --reload --port 8000
```

ترمینال دوم:

```bash
cd frontend
npm install
npm run dev
```

سایت در `http://localhost:5173` و API در `http://localhost:8000` اجرا می‌شود. Vite درخواست‌های `/api/*` را در حالت توسعه به FastAPI می‌فرستد.

## بررسی و ساخت

```bash
npm run check
npm run build
npm run preview
```

خروجی adapter-node در `build/` قرار می‌گیرد و با `HOST=127.0.0.1 PORT=4173 node build` اجرا می‌شود.

## اتصال تولیدی


## مسیرهای منتقل‌شده در Stage 61

- `/` صفحهٔ اصلی و پروژه‌های عمومی
- `/games`, `/mods`, `/localizations`
- `/project/:slug`
- `/community` — Coming Soon
- `/auth`, `/account`, `/creator`, `/creator/finance`
- `/admin`, `/admin/finance`, `/admin/identity`
- `/support`

## نکات مهاجرت

- تمام صفحات و اسکریپت‌های Stage 60 در ریشهٔ پروژه نگه داشته شده‌اند تا مرجع بازبینی و امکان بازگشت وجود داشته باشد.
- API و مدل‌های مالی Stage 60 حفظ شده‌اند؛ صفحهٔ مالی جدید به endpointهای موجود متصل است.
- در Stage 61، محتوای مرکزی وب‌سایت در API عمومی `/api/site-content` خوانده می‌شود. ویرایش، ذخیرهٔ draft، انتشار، تاریخچه و ساخت draft بازیابی فقط برای نقش `owner` در `/api/admin/site-content` مجاز است.
- Migration جدید `0013_site_content_versions` است. روی محیط موجود فقط پس از backup و با `alembic upgrade head` اجرا شود.
- نسخهٔ فعلی مدیریت هویت، متن‌ها، لوگوی مسیرمحور، ناوبری و فوتر را پشتیبانی می‌کند؛ بارگذاری فایل رسانه‌ای از پنل هنوز در این مرحله پیاده نشده است.
- کارت دانلود، لینک واقعی نسخهٔ عمومی API را مصرف می‌کند. برچسب «دانلود شده» فقط شروع دانلود در همان مرورگر را نشان می‌دهد، نه تأیید ذخیرهٔ کامل فایل.
- درگاه پرداخت واقعی و انتقال بانکی فعال نیستند.

## وضعیت اعتبارسنجی این بسته

- بک‌اند: `pytest -q` — ۷۸ تست موفق.
- Migrationها: `alembic upgrade head` روی SQLite خالی تا `0013_site_content_versions` موفق.
- `node --check` برای فایل‌های JavaScript قدیمی و فایل‌های پیکربندی JavaScript قابل اجراست.
- نصب پکیج‌های npm در محیط ساخت به‌دلیل در دسترس نبودن رجیستری تکمیل نشد؛ بنابراین `svelte-check` و `vite build` هنوز اجرا و تأیید نشده‌اند. برای تأیید نهایی فرانت‌اند باید `npm install`, `npm run check`, و `npm run build` در محیط دارای دسترسی به npm registry اجرا شوند.

## استقرار SvelteKit

برای نصب/به‌روزرسانی، اسکریپت `../deploy/deploy-web.sh` وابستگی‌ها را نصب می‌کند، `npm run check` و `npm run build` را اجرا می‌کند و برنامه را به‌صورت سرویس systemd روی `127.0.0.1:4173` بالا می‌آورد. نسخه‌ها در `/opt/ritro-web/releases/` نگهداری می‌شوند و در صورت شکست health check، نسخهٔ قبلی بازگردانده می‌شود. Node.js 20.19+ لازم است؛ Node 22 LTS پیشنهاد می‌شود.
