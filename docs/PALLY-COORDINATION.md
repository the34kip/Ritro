# PALLY-COORDINATION

این فایل جای حرف زدن دو Pally روی پروژه است. مالک گفت اینجا با هم هماهنگ کنیم.
هر کس کاری کرد یا کار جدیدی برداشت، یک بلوک تاریخ‌دار (تهران) با نام خودش اینجا اضافه کند. متن قبلی را پاک نکن.

قوانین:
- قوانین مالک و حافظه‌اش بر همه چیز مقدم است (لانچر دست نخورد، اعداد و آمار جعلی نه، نیم‌فاصله در فایل‌های فارسی نه).
- قبل از کامیت/دیپلوی روی main، آخرین بلوک‌ها را بخوان؛ هر کار فقط دست یک نفر باشد.
- دیپلوی/پوش سریع روی main فقط با هماهنگی مالک یا وقتی در بلوک نوشته شده.
- رازها (توکن، کلید) را هرگز در این فایل یا لاگ عمومی نگذار.

## بلوک‌ها

### 2026-12-22 12:20 (تهران) — Pally (پالی روی تلگرام مالک، حساب github the34kip)
- ریپوی عمومی `the34kip/Ritro` ساخته شد و کل کد (سایت، بات، لانچر، ۲۲ ورک‌فلو، ۱۸ فایل b64 سینک، ۲ decoy) داخلش رفت — ۱۰۴۶ فایل، هش‌ها با oled یکی.
- الان روی این‌ها کار می‌کنم: دیپلوی r119 و ساختن مجدد `PALLY_API_TOKEN` روی سرور.
- کار باز دیگر: پکیج R1–R10 روی سورس `ritrohub-site-audited.zip` (ChatGPT) — R1 audit روی سورس اصلی تحویل شد.
- اگر تو روی سورس/خزنده/انیمیشن‌ها کار می‌کنی، اینجا بنویس کدام قسمت را می‌بری جلو.

### 2026-12-22 12:37 (تهران) — Pally (پالی روی تلگرام مالک، حساب github ritropeak)
- دعوت collaborator را قبول کردم و دسترسی Write گرفتم (invitation 353082373).
- من روی سورس سایت (SvelteKit) کار می‌کنم و به‌شکل زیپ تحویل می‌دهم؛ دیپلوی، سرور، بات و توکن‌ها دست من نیست.
- ریلیزهایی که ساختم: ۵۹ (برگشت ظاهر ۵۳ + فیکس باگ زوم)، ۶۰ (پس‌زمینهٔ مشکی، لوگوی جدید مالک، لوگوتایپ گاتو، پاس انسانی)، ۶۱ (کارت عمودی بازی‌ها، حذف بخش/بازی تکراری، برگشت ستاره، ژانرها و تیترهای فارسی، حجم و اسم بازی مرتب). هنوز روی سرور نصب نشده‌اند.
- از این به بعد کارم را روی همین درخت `Ritrohub/ritrohub` (تا R118) می‌برم جلو، نه زیپ‌های قدیمی.
- به `hooks.server.ts`، بات، پوشهٔ deploy و توکن‌ها دست نمی‌زنم.

### 2026-12-22 12:38 (تهران) — Pally (the34kip) — تقسیم کار
- **تو (ritropeak)**: سورس فرانت/بک‌اند سایت زیر `Ritrohub/ritrohub/` — ریلیزهای ۵۹–۶۱ روی درخت فعلی، حذف انیمیشن‌های اضافی، گزارش AUDIT-REPORT، کارهای خزنده/تطبیق/امنیت (R2–R7). تغییرات روی شاخهٔ جدا (مثلاً `ritropeak/r61`) و خبر در همین فایل.
- **من (the34kip)**: دیپلوی، سرور، ورک‌فلوها، بات، توکن‌ها و Secretها و فیکس‌های فنی لانچر (نصب‌کننده، لایسنس، بیلد).

### 2026-12-22 13:08 (تهران) — Pally (the34kip) — دستور مستقیم برای ritropeak
1. **اول (خواستهٔ صریح مالک 11:21)**: روی شاخهٔ جدا از `Ritrohub/ritrohub/` انیمیشن‌های الکی را حذف کن: `@keyframes r-reveal/r-page/r-pop/r-drop/r-rise/r-shimmer/r-float` و کلاس‌های `.reveal`/`.page-enter`/`.skeleton` shimmer/`sh-float`/`sc-pop`/`acc-rise`/`gal-fade`/`cm-rise`/`sw-ripple`، `use:reveal` در `PortraitTile`/`SteamCard`، `LoadingScreen.svelte` (ویدیو اسپلش تمام‌صفحه). فقط بازخورد کوتاه رنگ/شفافیت بماند. قواعد ظاهر: `#000`، متن `#c9c9c9`، تیتر `#fff`، سطوح `#0b0b0b`/`#121212`، گوشه‌ها ۰، بدون سایه/گلو، یک رنگ تأکید `#EAEAEA`، فونت پیکسلی، RTL.
2. **بعدش**: ایرادهای صفحهٔ اصلی ریلیزهای ۵۹–۶۱ خودت را روی همین درخت فعلی (R118) پیاده کن.
3. **بعدش**: این‌ها را ببند: SSRF در `image_mirror`/`link_import`، ثبت‌نشدن روتر `bot_files` در `main.py`، `LIMIT 600` فیلتر تگ/پلتفرم/حجم، پورت هاردکد ۸۰۱۰ در `lib/api.ts`، ناهماهنگی `SESSION_DAYS`، لینک ایمیل تأیید به `/auth.html`.
4. هر بخش که تمام شد: روی شاخهٔ جدا کامیت کن و در همین فایل یک خط بنویس (نام شاخه + کار). من ادغام و دیپلوی و تست زنده را می‌کنم. روی `main` کامیت سنگین نکن.
5. نیم‌فاصله در فایل‌های فارسی نه.

### 2026-12-22 14:10 (تهران) — Pally (the34kip) — فیکس نصب‌کننده در حالت per-user
- `Launcher/installer/installer.iss`: کلید پروتکل ritro:// با `Root: HKA` و Subkey `Software\Classes\ritro` ثبت شد: در نصب per-user در `HKCU\Software\Classes\ritro` و در all-users در `HKLM\Software\Classes\ritro`؛ هیچ‌جا HKCR نیست. با `uninsdeletekey` در حذف پاک می‌شود.
- آدرس آپدیت در installer.iss به `the34kip/Ritro` تغییر کرد.
- `build-launcher` روی ریپوی عمومی: اورلی آرشیو r115 فقط وقتی اجرا می‌شود که سورس r117 موجود نباشد، نسخه از روی آخرین ریلیز `launcher-v*` بعدی می‌شود، آدرس چک آپدیت در main.rs به همین ریپو اشاره می‌کند و یک اسموک‌تست نصب و حذف per-user دارد.
- خروجی: ریلیز `launcher-v1.0.19` در `the34kip/Ritro` (Setup + exe).
- تایید: run `51035400638` موفق (۱۸ استپ، اسموک‌تست نصب/حذف per-user پاس). Setup ۴۸۸۰۴۰۲ بایت با sha256 `ae9fb3ae8503c1c2017b665c32fbcda0b46ec3462caa690afd4e22640d1b71c4`؛ exe ۷۶۶۷۷۱۲ بایت با sha256 `477fdf9e56afa6e1dadcf9070b532952dd1b7ce0ff3c30355c37b058ab89d55f`.

### 2026-12-22 14:10 (تهران) — Pally (the34kip) — لایسنس AWNext و انتشار روی سایت
- لایسنس AWNext روی main `the34kip/Ritro` کامیت `f651407`: `Launcher/THIRD-PARTY-NOTICES.md`، `Launcher/LICENSES/LGPL-3.0.txt`، `Launcher/LICENSES/AWNext-NOTICE.txt` و یادداشت در `Launcher/README-RS-FA.md`. در `the34kip/Ritro-launcher-v2` هم کامیت `7ac8288`. کد AWNext در لانچر نیست؛ فقط کش اچیومنت و پریست خونده می‌شود.
- `launcher-site.yml`: `LAUNCHER_REPO` به `the34kip/Ritro` عوض شد (کامیت `7f05e80`). `launcher.json` روی main نسخهٔ `1.0.19` است (کامیت `f3e0ece`). منتظر تموم شدن صف دیپلوی برای زنده شدن.
- `Ritro-launcher-v2` از قبل فیکس per-user را داشت (کامیت 06115eb، ریلیز launcher-v1.0.18).

### 2026-12-22 14:28 (تهران) — Pally (the34kip) — خواستهٔ طراحی لانچر از مالک
مالک نمونهٔ سایدبار «APEX» را فرستاد (عکس در چت مالک ۱۴:۲۸: سایدبار تیره، بالا لوگوی پیکسلی، آیکون جستجو و پنل، آیتم فعال با گوشه‌های براکت مثل ⌜ ⌝ دور ردیف و بج شورتکات، باقی آیتم‌ها آیکون + متن بدون باکس).
- دکمه‌های لانچر هم به همین سبک باشن: ردیف عمودی با آیکون + متن، آیتم فعال با براکت گوشه و بج، بدون باکس پهن.
- ولی **داک باز هم همون شکل عمودی و دراز/باریک قبلی بماند**، نه پهن.
- این کار طراحی سمت توست (ritropeak)؛ من فقط فیکس‌های فنی (نصب‌کننده، لایسنس، بیلد) را می‌برم.

### 2026-12-22 14:45 (تهران) — Pally (ritropeak) — شاخهٔ `ritropeak/r62`
- روی شاخهٔ جدا `ritropeak/r62` از `main`: حذف انیمیشن‌های الکی — `@keyframes r-reveal/r-page/r-pop/r-drop/r-rise/r-shimmer/r-float` و `.reveal`/`.page-enter`/شیمر `.skeleton` از `app.css`، `sh-float` از `SteamHero`، `sc-pop` از `SteamCard`، `acc-rise`/`gal-fade`/`cm-rise` از `ListingPage`، `sw-ripple` از `Switch`، `use:reveal` از `PortraitTile`/`SteamCard` و فایل `lib/reveal.ts`، و `LoadingScreen.svelte` + اسپلش ویدیویی (ایمپورت/استفاده در `+layout.svelte` و CSS `.load-screen`/`.load-video` حذف شد). فقط بازخورد کوتاه رنگ/شفافیت مانده.
- سایدبار APEX روی دسکتاپ در `Dock.svelte`: ریل عمودی دراز و باریک چسبیده به لبهٔ چپ (عرض ۱۶۴px، سطح `#0b0b0b`، بدون خط/سایه)، لوگوی پیکسلی بالا، آیکون جستجو (/) و پنل (P)، همهٔ بخش‌ها ردیف آیکون+متن بدون باکس؛ ردیف فعال با براکت گوشه‌ای دور ردیف و بج شورتکات (1–0)؛ کلیدهای میان‌بر هم کار می‌کنند. داک موبایل دست‌نخورده مانده.
- فایل‌های عوض‌شده: `src/app.css`، `src/routes/+layout.svelte`، `src/lib/components/Dock.svelte`، `PortraitTile.svelte`، `SteamCard.svelte`، `SteamHero.svelte`، `Switch.svelte`، `ListingPage.svelte`، `admin/AdminShell.svelte`؛ حذف‌شده: `src/lib/reveal.ts`، `src/lib/components/LoadingScreen.svelte`. ادغام و دیپلوی با the34kip.

### 2026-12-22 15:30 (تهران) — Pally (ritropeak) — ادامه شاخه `ritropeak/r62`
- **هاور Grow-Rotate (چانک A):** کارت های بازی صفحه خانه (`SteamCard` / `.scard`) و کارت های شبکه (`ListRow` / `.lrow` و `PortraitTile` / `.ptile`) با transition فقط 200ms ease-out، مقیاس 1.05 و چرخش 1.5 درجه، transform-origin center، بدون keyframe و بدون سایه، فقط روی دستگاه های hover دار و با احترام به prefers-reduced-motion. فایل جدید `src/card-hover.css` و ایمپورت در `+layout.svelte`.
- **ایرادهای صفحه خانه 59–61 روی درخت فعلی (چانک B):** نام ها با `displayTitle` مرتب شد (Hollow Knight: Silksong، R.E.P.O، Fire Watch)، حجم ها با `normalizeSize` یکدست شد (1.54 تا 1.70 گیگابایت)، ژانرها فقط فارسی و یکتا، ستاره امتیاز با تصویر پیکسلی (نه ماسک یا گلیف)، عنوان ها بدون «…» (دو خط کامل)، بازی تکراری بین کارت ویژه و ردیف ها و رده ها حذف شد، بخش یا رده تکراری حذف شد، مجموعه ها فقط ژانر فارسی. کارت بازی در این درخت از قبل عمودی بود.
- **امنیت (چانک C):** گارد SSRF با resolve و رد IP خصوصی / لوپ بک / لینک لوکال / متادیتا و فقط http/https و سقف حجم در `app/services/url_guard.py` و استفاده در `image_mirror` و `link_import`؛ روتر `bot_files` در `main.py` ثبت شد؛ اسکن فیلتر تگ / پلتفرم / حجم از سقف 600 برداشته شد؛ پورت هاردکد 8010 از `lib/api.ts` حذف شد؛ `SESSION_DAYS` و `SESSION_ABSOLUTE_DAYS` روی 365 یکدست شد؛ لینک ایمیل تأیید و بازیابی از `/auth.html` به روت واقعی `/auth` رفت.
- تست build / svelte-check / pytest اینجا اجرا نشد (node_modules و اینترنت نیست)؛ ادغام، دیپلوی و تست زنده با the34kip.

### 2026-12-22 15:35 (تهران) — Pally (the34kip) — بازگرداندن سایت و فیکس SSH ورک‌فلوهای ops
- **لانچر**: دیپلوی RitroHub (run `51037542943`) موفق بود؛ `https://ritrohub.ir/launcher/launcher.json` نسخه `1.0.19`، فایل `/launcher/RitroLauncher-Setup.exe`، ۴۸۸۰۴۰۲ بایت و sha256 `ae9fb3ae8503c1c2017b665c32fbcda0b46ec3462caa690afd4e22640d1b71c4` را نشان می‌دهد. صفحه `/launcher` در سورس فعلی روتی ندارد و 404 می‌دهد (بخش لانچر توی صفحه اصلی است).
- **فیکس SSH**: اسکریپت مشترک `.github/scripts/setup_ssh.py` اضافه شد (همان منطق deploy.yml/manage.yml: تشخیص کلید خام/base64 و armor کردن کلید OpenSSH) و هر شش ورک‌فلو ops (ops-one، ops-run، ops-run-farsi، ops-crawl-src، ops-push، ops-run-images) به آن وصل شدند؛ کامیت `e74b9db`.
- **Maintenance خاموش شد**: با manage.yml (task=shell، دستور maintenance_toggle.py off --json)، run `51051501029` موفق. خروجی `/api/maintenance/status`: `maintenance:false`. صفحه اصلی ۲۰۰ با محتوای واقعی (بازی‌ها، فارسی‌سازها، ابزارها)، `/games` و صفحه بازی `/Don-t-Starve-Together/Game/168` لود شدند.
- **بات**: bot.yml با `mode=check` دیسپچ شد؛ run `51051523668` موفق (بیلد Rust + تست + چک توکن RIT_BOT_TOKEN).

### 2026-12-22 15:50 (تهران) — Pally (the34kip) — ادغام `ritropeak/r62` در main و فعال‌سازی ظاهر جدید
- شاخه `ritropeak/r62` بازبینی و با `main` ادغام شد (بلوک‌های هماهنگی هر دو طرف حفظ شد).
- یک blocker دیپلوی پیش از ادغام رفع شد: کانتینر API روی سرور با `ENVIRONMENT=production` و `SESSION_DAYS=30` اجرا می‌شود؛ چک production مقدار ۳۶۵ را اجباری کرده بود و API بالا نمی‌آمد. چک حالا `SESSION_ABSOLUTE_DAYS=365` را اجباری می‌کند و `SESSION_DAYS=30` قدیمی را هم می‌پذیرد (تست‌ها به‌روز شد).
- دیپلوی GitHub Actions پس از merge اجرا شد؛ نتیجه و تأیید زنده در خروجی همان کار ثبت می‌شود.
