# یادداشت جدا: نسخه موبایل سایت (PWA) و صفحه دانلود لانچر/موبایل

درخواست مالک در 2026-12-24 04:59: «نسخه موبایل سایت (ریسپانسیو/PWA)» و «صفحه دانلود لانچر و موبایل مثل صفحه دانلود استیم با کارت‌های ویندوز/اندروید، دکمه دانلود، نسخه/نیازمندی‌ها/تغییرات». این دو بخش frontend سایت (`Ritrohub/ritrohub/RitroHUB.ir/frontend`) هستند و در کار فعلی (اسکلت لانچر Qt) پیاده نشده‌اند؛ این فایل نقشه و تصمیم‌های اولیه‌شان است تا کار جداگانه شروع شود.

## ۱) نسخه موبایل سایت (ریسپانسیو + PWA)

### هدف
- همان سایت Svelte با بریک‌پوینت‌های موبایل درست، ناوبری پایین‌شاشه، مناسب لمس، راست‌به‌چپ کامل، بدون اسکرول افقی و بدون عناصر سنگین.
- قابل نصب به‌عنوان PWA (manifest + service worker + آیکون + اسپلش) و کارکرد پایه آفلاین.
- هم‌راستا با تصمیم مالک برای نسخه موبایل: محتوای دانلود بازی در نسخه موبایل نمایش داده نمی‌شود؛ تمرکز روی ماینکرفت، فروشگاه RP/کازمتیک، دوستان/چت/صدای گروهی روی شبکه مجازی، بازی با دوستان، شبکه اجتماعی ریترو و مدیریت بازی‌های حساب. (نقشه API همین الان در `app/api/mobile_app.py` و `docs/MOBILE-APP-FA.md` هست.)

### فایل‌ها/نقاط تماس پیشنهادی
- `src/app.html`: `<meta name="theme-color">` مشکی، `apple-mobile-web-app-capable`، viewport با `viewport-fit=cover`.
- `static/manifest.webmanifest`: نام «ریتروهاب»، `display: standalone`، آیکون‌های ۱۹۲/۵۱۲ از لوگوی گربه، `start_url: /m` یا `/`، `orientation: portrait`، `dir: rtl`, `lang: fa`.
- `static/sw.js`: نسخه `ritro-vN`، پیش‌کش صفحه اصلی/آفلاین/فونت/لوگو، استراتژی network-first برای API و cache-first برای دارایی‌ها؛ صفحه آفلاین موجود دوباره استفاده شود.
- `src/routes/+layout.svelte`: تشخیص عرض/کلاس `is-mobile`، داک پایین موبایل (فروشگاه، کتابخانه/بازی‌های من، دوستان، فروشگاه RP، حساب) با `env(safe-area-inset-bottom)`، مخفی‌کردن داک دسکتاپ و هدر بزرگ در موبایل.
- `src/routes/m/+page.svelte` (یا همان مسیرهای موجود با بریک‌پوینت): صفحه خانه موبایل با بخش‌های bootstrap موبایل؛ کارت‌های بزرگ‌تر لمسی، گرید ۲ ستونه/۳ ستونه.
- مسیرهای موبایل: `/m/minecraft`، `/m/shop`، `/m/friends`، `/m/chat/[id]`، `/m/lan`، `/m/games` (بازی‌های حساب از `/api/launcher/library`)، `/m/me`.
- `src/app.css`: بریک‌پوینت‌های `max-width: 720px` و `(hover:none) and (pointer:coarse)` (همان الگوی موجود سایت برای زوم)، حداقل هدف لمسی ۴۴px، حذف hover-only، شیشه/سایه اضافه نشود (قوانین طراحی مالک: مشکی، گوشه صفر، بدون حاشیه).
- `src/routes/download/` یا صفحه دانلود (بخش بعد) لینک نصب PWA و اپ اندروید.

### APIهایی که همین حالا آماده‌اند
- `/api/mobile/bootstrap` (بخش‌ها و مسیرهای مجاز/ممنوع)، `/api/mobile/minecraft`
- `/api/shop/items`, `/api/shop/wallet`, `/api/shop/buy`, `/api/shop/purchases`, `/api/shop/refund-policy`
- `/api/launcher/social/state`, `/api/launcher/friends/*`, `/api/launcher/chat/{id}`, `/api/launcher/invites`, `/api/launcher/party/{code}`, `/api/launcher/voice/{room}` (WebSocket)
- `/api/launcher/lan` (گزارش شبکه مجازی)، `/api/launcher/library` (بازی‌های حساب)
- قوانین مالک: موبایل نباید `/api/downloads`, `/api/feed`, `/api/listings` را صدا بزند یا محتوای دانلود نشان دهد (لیست `blocked_routes` در bootstrap).

### کارهای بعدی
1. اسکلت PWA و manifest/sw + آیکون‌ها + تست نصب روی اندروید.
2. بریک‌پوینت‌های سراسری و داک پایین؛ تست RTL و safe-area.
3. صفحات `/m/*` با داده‌های بالا.
4. اتصال چت/صدا/LAN و تست روی موبایل واقعی.
5. تصمیم مالک: آیا نسخه موبایل سایت هم صفحه‌های عمومی سایت (مثل کامنت‌ها/پروفایل اعضا) را نشان می‌دهد یا فقط بخش‌های موبایل.

## ۲) صفحه دانلود لانچر و موبایل (مثل صفحه Download استیم)

### هدف
یک صفحه `/download` (جدا از `/downloads` که فهرست اقلام است) در ظاهر سایت: مشکی، گوشه صفر، بدون حاشیه، لهجه `#EAEAEA`، فونت Estedad، کارت‌های بزرگ کنار هم.

### چیدمان پیشنهادی
- تیتر صفحه: «دانلود ریترو» + یک خط توضیح.
- کارت **ویندوز** (Ritro Launcher Qt): آیکون ویندوز، نسخه (از `static/launcher/launcher-qt.json`)، حجم، تاریخ انتشار، دکمه اصلی «دانلود نصب‌کننده» (`RitroLauncher-Qt-Setup.exe`) + دکمه دوم «نسخه پرتابل» (در صورت وجود)، بخش نیازمندی‌ها (ویندوز ۱۰/۱۱ ۶۴بیتی، ۲۰۰ مگ فضای دیسک، اینترنت)، لیست تغییرات نسخه (چند بولت از ریلیز GitHub).
- کارت **اندروید** (اپ موبایل یا PWA): آیکون اندروید، نسخه از `static/launcher/mobile.json` (فایل جدید)، دکمه «دانلود APK» در صورت انتشار اپ، و دکمه «افزودن به صفحه اصلی / نصب PWA» که به `manifest.webmanifest` و راهنمای نصب اشاره می‌کند.
- بخش کمکی: «نسخه قبلی (Rust)» به‌صورت لینک کم‌رنگ برای سازگاری.
- تیک‌ها/لیست تغییرات: از یک فایل JSON (`static/launcher/changelog.json`) یا از بدنه ریلیزهای GitHub خوانده شود.

### منابع داده
- `static/launcher/launcher.json` موجود (نسخه ۱.۰.۲۶ لانچر Rust) و فایل جدید `static/launcher/launcher-qt.json` که ورک‌فلو `build-launcher-qt.yml` بعد از هر ریلیز به‌روزش کند: `{version, tag, file, size_bytes, sha256, released_at, requirements[], changelog[]}`.
- `static/launcher/mobile.json` برای اپ/نسخه موبایل (خالی تا وقتی APK هست؛ در نبودش کارت PWA).
- به‌روزرسانی خودکار سمت سایت با blurring نیست: فایل‌های استاتیک کافی است.

### فایل‌های پیشنهادی
- `src/routes/download/+page.svelte` و `+page.ts` (خواندن JSONها)
- `static/launcher/launcher-qt.json`, `static/launcher/mobile.json`
- لینک در هدر/فوتر (کنار لینک فعلی دانلود) و در صفحه `/about`.
- استایل‌ها در `app.css` با کلاس‌های `download-*` (بدون کلاس تکراری، بدون border-radius).

### معیار پذیرش
- در دسکتاپ دو کارت کنار هم، در موبایل زیر هم؛ دکمه دانلود مستقیم کار کند؛ نسخه/حجم/نیازمندی‌ها/تغییرات دیده شود؛ لینک‌ها با `launcher-qt.json` همگام باشند؛ در تست موبایل اسکرول افقی نباشد.
