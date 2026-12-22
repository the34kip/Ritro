# به‌روزرسانی سرور از گیت‌هاب + اجرای فرمان روی سرور

## ۱) به‌روزرسانی خودکار سرور (self-update)

سرور خودش `main` را از مخزن عمومی گیت‌هاب می‌گیرد، بیلد می‌کند و کانتینرها را ری‌استارت می‌کند؛ دیگر لازم نیست فایل‌ها با rsync از GitHub Actions روی لینک کند سرور منتقل شوند.

- اسکریپت: `scripts/self_update.sh` — روی سرور در `/opt/ritro-deploy/self-update.sh` نصب می‌شود.
- مخزن روی سرور: `/opt/ritro-repo` (کلون کم‌عمق از `https://github.com/the34kip/Ritro.git`).
- مراحل: قفل (flock) ← git fetch/reset به `origin/main` ← اجرای `apply_sync.py` و `apply_paid` روی چک‌اوت ← کپی در `/opt/ritro-deploy/{app,alembic,scripts,frontend-src,frontend-static}` ← بکاپ از فرانت و کد داخل کانتینر API در `/opt/ritro-deploy/backups/<زمان>` (۳ بکاپ آخر نگه داشته می‌شود) ← `docker cp` و `alembic upgrade head` و ری‌استارت API ← بیلد فرانت با `node:20-alpine` و ری‌استارت web ← بررسی سلامت `127.0.0.1:8010/api/health` و `127.0.0.1:3010`.
- اگر بیلد یا سلامت شکست بخورد، فرانت و کد API به‌طور خودکار از بکاپ برمی‌گردند (rollback).
- لاگ: `/var/log/ritro-self-update.log` (زیر ۱ مگابایت کوتاه می‌شود).
- وضعیت آخرین استقرار: `/opt/ritro-deploy/self-update.state` (SHA، زمان، SHA قبلی، مدت بیلد).

### روش‌های اجرا

1. ورک‌فلو `self-update.yml` (workflow_dispatch):
   - `mode=update` با `force=false` فقط اگر `main` از آخرین استقرار جلوتر باشد به‌روزرسانی می‌کند (`--if-changed`).
   - `mode=update` با `force=true` همان کامیت را هم دوباره مستقر می‌کند.
   - `mode=check` فقط SHA ریموت را با SHA مستقرشده مقایسه می‌کند.
   - `mode=status` وضعیت آخرین استقرار را نشان می‌دهد.
2. تایمر systemd (یا cron اگر systemd نبود) هر ۵ دقیقه `/opt/ritro-deploy/self-update.sh --if-changed --cron` را اجرا می‌کند. خاموش کردن موقت: حذف فایل `/opt/ritro-deploy/self-update.auto`؛ روشن کردن: `touch /opt/ritro-deploy/self-update.auto`.
3. ورک‌فلو `Deploy RitroHub` هم دیگر rsync نمی‌کند؛ بعد از `apply_sync` و کامیت، همین اسکریپت را روی سرور صدا می‌زند.

## ۲) اجرای فرمان روی سرور (cmd)

ورک‌فلو `cmd.yml` (workflow_dispatch) یک دستور شل را روی سرور با همان کلید SSH دیپلوی اجرا می‌کند:

- ورودی `cmd`: دستور (مثلا `docker ps --format '{{.Names}} {{.Status}}'`).
- ورودی `timeout_sec`: پیش‌فرض ۱۲۰ ثانیه، بین ۵ تا ۶۰۰.

چرا این گزینه به جای پنل HTTP عمومی:
- هیچ پورت یا مسیر عمومی روی سرور باز نمی‌شود؛ احراز هویت همان دسترسی نوشتن به مخزن گیت‌هاب است (فقط صاحب مخزن/پالی می‌تواند dispatch کند) و همه اجراها در تاریخچه Actions ثبت می‌شود.
- کلید یا رمز جدیدی برای چرخش و نشت وجود ندارد.
- هزینه: هر اجرا حدود ۴۰ تا ۶۰ ثانیه زمان راه‌اندازی رانر گیت‌هاب دارد و لاگ‌ها عمومی هستند (مخزن عمومی است). برای همین خروجی قبل از چاپ فیلتر می‌شود (توکن‌ها، کلیدها، پسوردها و رشته اتصال دیتابیس ماسک می‌شوند) و هیچ رمزی نباید داخل متن دستور گذاشته شود. کارهای حساس یا طولانی (مثل self-update) ورک‌فلوی جدا دارند.
