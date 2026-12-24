# Ritro Launcher — نسخه Qt (Python + PySide6)

لانچر دسکتاپ ریترو با PySide6/Qt. فروشگاه، کتابخانه، دانلودر با ادامه، دوستان/چت/صدا، شبکه مجازی ZeroTier، فروشگاه RP، اچیومنت، سیو گیت‌هاب، استیم و حالت آفلاین. این نسخه بازنویسی لانچر Rust است؛ کد Rust در `Launcher/` دست‌نخورده به‌عنوان مرجع می‌ماند.

## اجرا از سورس

```bash
cd LauncherQt
python3 -m venv .venv
# ویندوز: .venv\Scripts\activate   لینوکس/مک: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

دارایی‌های برند (لوگو، گربه، کاشی پس‌زمینه، فونت Estedad، آیکون‌های پیکسلی) از `Launcher/assets` خوانده می‌شوند؛ برای بسته‌بندی در یک پوشه مستقل، آن پوشه را در `LauncherQt/assets` کپی کنید یا متغیر `RITRO_ASSETS` را به مسیرش بدهید.

## ساخت با GitHub Actions (بدون نصب Qt روی سیستم خودت)

1. در GitHub به تب Actions برو و گردش‌کار **build-launcher-qt** را اجرا کن (یا فقط `LauncherQt/` را تغییر بده تا با پوش خودش اجرا شود).
2. خروجی‌ها در Artifacts با نام `RitroLauncherQt-windows`:
   - `RitroLauncher-Qt.exe` (تک‌فایلی)
   - `RitroLauncher-Qt-Setup.exe` (نصب‌کننده؛ نصب per-user یا all-users، میانبر، پروتکل `ritro://`)
3. اگر تگ `launcher-qt-v<نسخه>` وجود نداشته باشد، ریلیز GitHub هم ساخته می‌شود و به‌روزرسانی خودکار داخل برنامه همان را می‌بیند.

نسخه برنامه در `ritro_launcher/__init__.py` (`APP_VERSION`) است؛ برای انتشار بعدی همان عدد را بالا ببر.

## تست‌ها

```bash
cd LauncherQt
pip install -r requirements-dev.txt
python -m pytest -q tests
```

تست‌ها بدون Qt اجرا می‌شوند (هسته خالص): مدل‌ها، دانلودر با سرور محلی و Range، نصب/بکاپ، استیم و VDF، ZeroTier، اچیومنت، سیو، برابری ترجمه‌ها.

## وضعیت و نقشه

- `PLAN-FA.md`: معماری، نقشه فایل‌ها، جدول وضعیت چک‌لیست و مراحل بعد.
- `NOTE-MOBILE-AND-DOWNLOAD-PAGE-FA.md`: یادداشت درخواست‌های جدید مالک برای نسخه موبایل/PWA سایت و صفحه دانلود لانچر/موبایل (جدا از این لانچر).

## نکته‌های عیب‌یابی

- متن‌ها مربع/بدون فونت: پوشه دارایی‌ها پیدا نشده؛ `Launcher/assets` باید کنار پروژه یا داخل بسته باشد (`--add-data assets;assets`).
- دانلود فایل‌های سرور ریترو: اول از صفحه «حساب» وارد شو (رمز یا توکن API).
- استخراج rar/7z: 7-Zip یا WinRAR روی سیستم لازم است؛ zip داخلی است.
- ZeroTier: روی ویندوز دکمه «نصب ZeroTier» در صفحه دوستان نصب سایلنت را انجام می‌دهد؛ شبکه پیش‌فرض همان شبکه عمومی ریترو است.
