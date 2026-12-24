# بازبینی ritropeak دور سوم: فیکس های سایت و لانچر v0.3.5 (تسک ۱۰)

تاریخ: 2026-12-24 (تهران)
نویسنده: ritropeak

مبنا: main روی کامیت `d4cdbf8f30a2378ec4c4b03bdef3cccd65fcc7e1` (24 Dec 17:24Z). تگ `launcher-qt-v0.3.5` روی کامیت `e1fa9546215837f4cfc70aed68993db5c8ece17a`. دستور کار: `docs/PALLIES-TASKS-FA-10.md` (۲۰:۴۵).

روش و منابع:
- کد سایت، لانچر و بک اند: خواندن مستقیم فایل های main (read-only). هیچ فایلی تغییر نکرد؛ خروجی فقط همین سند و یک خط در PALLY-COORDINATION است.
- اسکرین شات ها: artifact «launcher-qt-smoke» از اجرای 51628528180 (head `de9dfea27`، v0.3.5): 8 تصویر 1360x880، offscreen، API آفلاین روی http://127.0.0.1:9. در summary.json مقدار errors خالی و RESULT: OK است؛ crash.log فقط هشدار QFontDatabase درباره پوشه فونت Qt دارد. اندازه گیری ها از پیکسل تصاویر است (مختصات x)، نه حدس چشمی.
- انتشار: release `launcher-qt-v0.3.5` (id 496379477) در 16:53:35Z؛ build run 51628528244 با نتیجه success. تگ به کامیت `e1fa954` اشاره می کند که یک کامیت بعد از build (`de9dfea`) است و تنها تفاوتش `Bot/data/rit_bot_site_library.json` است؛ پس درخت LauncherQt در تگ همان build است.
- تست نشد: اجرای واقعی روی ویندوز، API زنده (SMOKE_LIVE)، پنجره 1100x720، رندر سایت در مرورگر واقعی.

---

## خلاصه

سایت:
1. مخفی شدن h1 صفحه 404 (F1): fixed.
2. حذف نیم فاصله از متن 404 (F2): fixed.
3. eyebrow انگلیسی «RITRO / ERROR» (F3): still open.
4. برش PNG تصویر 404 به خود طرح با 12px حاشیه (F4): fixed.
5. فایل webp خراب 404 (F5): fixed (فایل حذف شد).
6. service worker (F6): partially - SHELL با ?v=3 هماهنگ شد ولی VERSION با sync برگشته به ritro-v5.
7. کف opacity اسلایدر تایل (T1): fixed.
8. نوار روشن لبه راست کاشی (T2): still open (فایل سایت و لانچر یکی است).
9. کاشی 128px و شفافیت (T3): partially - 128px برابر شد، 0.42 در برابر 0.40.
10. مقایسه رشته تایل با ?v=7 (T4): still open.

لانچر v0.3.5:
1. RTL: lead_align و همه ویجت ها fixed؛ ولی متن painted کارت (GameCard) هنوز در RTL چپ است (partially، P1).
2. توست خطای خام: fixed.
3. مربع tofu به جای «⋯»: fixed.
4. کادر جستجو: fixed.
5. ناوبری تکراری و دو «ورود به حساب»: fixed.
6. بریدگی دکمه همگام سازی: fixed.
7. «رنگ لهجه»: fixed («رنگ تأکید»).
8. 39 کلید با نیم فاصله: fixed (صفر نیم فاصله در i18n.py)؛ ولی ترکیب ها با فاصله نوشته شدند نه چسبیده.
9. تم هم تراز با سایت: fixed در پالت و تایپ اسکیل؛ سواچ لهجه با پالت سایت یکی نیست (P2).
10. انیمیشن ها و محافظ طول عمر: fixed.
11. مسیر عکس ها برابر steamArt.ts سایت: fixed.
12. اتوماسیون (بیلد، smoke، تگ): کار می کند.
13. لایسنس: سمت لانچر ساخته شد؛ مسیر بک اند `/api/launcher/licenses` وجود ندارد (P1).
14. ورود سریع از سایت: سایت مسیر `/login` و پشتیبانی `ritro://` ندارد؛ دکمه به 404 می رسد (P1).

از دور ۲ هیچ مورد P0 باقی نمانده است.

---

## ۱) فیکس های سایت پس از دور ۲

کامیت های مرتبط: `bd8e8eadb` (طرح جدید 404)، `cfd5b61ba` (sw v6)، `68ab1a3eb` (?v=2)، `6eed6f40d` و `04dbefbb7` (webp)، `880bcadf8` (sync r113)، `cd1e31056` (h1 مخفی، نیم فاصله 404، opacity تایل، حذف webp، sw v7)، `00de3d713` (sync r113 دوباره، ۱۸ ثانیه بعد از cd1e31056)، `062f9bfa2` (برش PNG).

| # | مورد | وضعیت | شاهد | اولویت |
|---|---|---|---|---|
| F1 | h1 صفحه 404 دیده می شود | fixed | `src/routes/+error.svelte:18` کلاس `visually-hidden` دارد و قاعده `.visually-hidden` در `<style>` همان کامپوننت (خط 36) تعریف شده؛ در markup خط دیگری از H1 دیده نمی شود. تأیید از کد. | P1 |
| F2 | نیم فاصله در متن 404 | fixed | `+error.svelte:21` «این صفحه نیست، شاید آدرس عوض شده. میتونی برگردی به خونه یا فهرست دانلودها رو ببینی» و دکمه «دیدن دانلودها»؛ در متن فایل نیم فاصله نیست. تأیید از کد. | P1 |
| F3 | eyebrow «RITRO / ERROR» | still open | `+error.svelte:16` هنوز `<span class="eyebrow">RITRO / ERROR</span>` است. | P2 |
| F4 | حاشیه شفاف زیاد PNG | fixed | کامیت `062f9bfa2`. `404-art.png` الان 689x740 حالت LA است؛ محدوده غیرشفاف (12,12)-(677,728) یعنی 12px حاشیه در هر طرف. در `+error.svelte:20` با `width=689 height=740` و `?v=3` می آید. | P2 |
| F5 | webp خراب 404 | fixed | `static/assets/404-art.webp` در main وجود ندارد (۴۰۴)؛ در SHELL هم نیامده؛ فقط png سرو می شود. | P1 |
| F6 | sw.js و کش 404 | partially | SHELL حالا `/assets/404-art.png?v=3` دارد (sw.js:24) که با آدرس صفحه یکی است. ولی `VERSION = 'ritro-v5'` است (sw.js:17): در `cd1e31056` برابر ritro-v7 بود و sync بعدی (`00de3d713`) فایل sw.js را از آرشیو سایت برگرداند. اثر عملی کم است چون URL تصویر ?v=3 است، ولی کش نسخه های قبلی جدا/پاک نمی شود و قصد v7 بی اثر شد. | P2 |
| T1 | کف opacity 0.5 تایل | fixed | `SiteBackground.svelte:40` برابر `Math.min(60, Math.max(0, Number(opacity) || 0)) / 100` و خط 108 `style opacity:${alpha}`؛ کف `Math.max(alpha, 0.5)` حذف شد. در CSS سراسری هم قاعده ای روی opacity این عنصر نیست (app.css:156 فقط site-bg-layer). پس اسلایدر 0 تا 60 درصد کامل اثر می کند. | P1 |
| T2 | نوار روشن لبه راست کاشی | still open | `static/assets/brand/bg-tile.jpg` (512x512، 9351 بایت) هنوز دو نوار روشن عمودی در لبه راست (x حدود 455 تا 505) دارد؛ `Launcher/assets/brand/bg-tile.jpg` بایت به بایت همان فایل است. در اسکرین شات های 01-store، 05-shop و 08-minecraft ستون های عمودی هر 128px دیده می شود. | P1 |
| T3 | برابری مقیاس و شدت کاشی | partially | `theme.py` الان `TILE_SIZE = 128` دارد (برابر `background-size:128px` سایت، SiteBackground.svelte:127). ولی `TILE_OPACITY = 0.42` در برابر پیش فرض 40 سایت (alpha 0.40). | P2 |
| T4 | مقایسه تایل با ?v=7 | still open | `SiteBackground.svelte:106` هنوز `imageSrc === DEFAULT_BACKGROUND_IMAGE` است و `api.ts:281` مقدار `/assets/brand/bg-tile.jpg?v=7` دارد؛ آدرس ذخیره شده بدون query به صورت img تمام صفحه می رود نه tile. | P2 |
| T5 | pixelated روی tile | unchanged | تصمیم قبلی: pixelated لازم نیست (تصویر طرح نرم است، نه پیکسل آرت). ok. | - |

نکته sync: overlay های `880bcadf8` و `00de3d713` فایل های سایت را از آرشیو r113 بازنویسی می کنند؛ در این بازه تنها اثری که دیدم برگشتن VERSION در sw.js بود. بقیه فیکس های cd1e31056 (h1، نیم فاصله، opacity) در main سر جایشان هستند.

---

## ۲) لانچر v0.3.5

### ۲.۱ انتشار، بیلد و اتوماسیون

- تگ `launcher-qt-v0.3.5` به `e1fa954` اشاره می کند؛ release در 16:53:35Z با دو asset منتشر شد: `RitroLauncher-Qt.exe` (52,316,045 بایت) و `RitroLauncher-Qt-Setup.exe` (53,785,920 بایت).
- `build-launcher-qt.yml`: pytest روی tests → compileall → کپی `Launcher/assets` به `LauncherQt/assets` (به همراه appicon) → PyInstaller onefile → بررسی PE و حجم → Inno Setup با نسخه خوانده شده از `ritro_launcher/__init__.py` (0.3.5) → آپلود artifact → `gh release create` فقط اگر تگ جدید باشد. run 51628528244 success بود.
- `launcher-qt-smoke.yml`: روی push به LauncherQt اجرا می شود؛ smoke offscreen، آپلود artifact، و در صورت fail شدن smoke، run را fail می کند. run 51628528180 success بود؛ artifact 17785666201.
- تست ها: `tests/test_core.py`، `tests/test_accent.py`، `tests/test_ui_imports.py` (۱۹ تابع تست) در بیلد اجرا می شوند. تستی برای RTL متن painted یا لینک ورود سریع نیست (پیشنهاد P2).
- وضعیت: fixed. "اتوماسیون و انتشار درست کار می کند".

### ۲.۲ تم هم تراز با توکن های سایت

| مورد | لانچر (theme.py / config.py) | سایت | وضعیت |
|---|---|---|---|
| BG | `#000000` | `#000` | fixed |
| SURFACE / SURFACE2 / SURFACE3 | `#0b0b0b` / `#121212` / `#121212` | `#0b0b0b` / `#121212` | fixed |
| HOVER / LINE / LINE2 / FIELD_LINE | `#1c1c1c` / `#1a1a1a` / `#2c2c2c` / `#2a2a2a` | همان | fixed |
| TITLE / TEXT / MUTED / FAINT | `#ffffff` / `#c9c9c9` / `#9a9a9a` / `#666666` | همان | fixed |
| accent و accent_ink | `#EAEAEA` و روشنایی WCAG (آستانه 0.179) | `resolveAccent` و `accentInk` (api.ts:252-263) | fixed |
| صعود مقیاس زمانی | DUR_PRESS 90 / FAST 120 / HOVER 190 / MOVE 180 / REVEAL 220 | قرارداد R1 | fixed |
| TILE_SIZE | 128 | 128px | fixed |
| TILE_OPACITY | 0.42 | پیش فرض 40 | partially (P2) |
| اندازه متن پایه | `QWidget { font-size: 14px }` | `--fs-body: 15px` (app.css:59) | partially (P2) |
| h1 / h2 / h3 | 28 / 22 / 18 | clamp 26..36 / 20..24 / 17..20 | fixed |
| سواچ لهجه | `#EAEAEA`، `#FF9F43`، `#4DA3FF`، `#4CD97B`، `#FF5C8A` (config.py:18) | پالت صفحه ادمین: `#d64545` (به پیش فرض نگاشت می شود)، `#e0e0e0`، `#C9A227`، `#8FA3AD`، `#A85D5D`، `#8E7CC3` (admin/identity/+page.svelte:47-53) | still open (P2). کامنت بالای همان خط می گوید «Same accent choices the site accepts» که درست نیست؛ فقط `SITE_REJECTED_ACCENTS` با `resolveAccent` سایت یکی است. رنگ های اشباع شده ای که سایت عمدا کنار گذاشته، در لانچر پیشنهاد می شوند. |
| eyebrow letter-spacing | 2px در QSS (theme.py) | .16em | ok؛ در اسکرین شات 03 «بازی» درست و چسبیده رندر شده. |

### ۲.۳ RTL

| مورد | وضعیت | شاهد |
|---|---|---|
| `lead_align` | fixed | `widgets.py:51-53` برابر `Qt.AlignLeft | Qt.AlignVCenter` با توضیح منطقی بودن فلگ ها در RTL. |
| عنوان ها، لیبل فرم ها، متن خالی، h1 ها | fixed | در هر ۸ اسکرین شات راست هستند؛ نمونه عددی: متن «در حال گرفتن فهرست» در 01-store از x=1204 تا 1334 است (چسبیده به لبه راست). |
| گرید کتابخانه از راست | fixed | در 02-library کارت x=856..1016 است و از راست شروع می شود. |
| ستون های صفحه بازی | fixed | 03-game: ستون اصلی (اچیومنت ها + مشخصات) راست، دوستان در حال بازی چپ؛ `steam_game.py` ستون وزن 2 را اول اضافه می کند. |
| متن painted کارت (GameCard) | partially | `widgets.py:567` برابر `align = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter` و در `paintEvent` به drawText عنوان و متا داده می شود. در 02-library کارت x=856..1016 است ولی عنوان «Smoke Test Game» x=857..980 و «1.0» از x=857 یعنی چسبیده به لبه چپ کارت؛ در RTL باید به لبه راست (شروع) بچسبد. با layoutDirection راست به چپ، drawText هم فلگ ها را منطقی می خواند؛ همان `Qt.AlignLeft` باید بماند. P1. |
| متن DockItem قدیمی | still open | `widgets.py:1025` همان الگوی `(Qt.AlignRight if rtl else Qt.AlignLeft)` را دارد؛ این Dock در پنجره Steam-like استفاده نمی شود، پس اثر زنده ندارد (تأییدنشده). P2. |
| گرید فروشگاه RP | still open | `pages/shop.py:75` در RTL `Qt.AlignRight` را به `grid.addWidget` می دهد (همان باگ L1). در اسکرین شات صفحه خالی بود؛ اثرش روی آیتم ها تأییدنشده. P2. |

### ۲.۴ انیمیشن ها

- کتابخانه انیمیشن (scale 1.045 و rotate 1.2 درجه، 190ms، InOutQuad) در `GameCard` (widgets.py:546-552 و 499-501)؛ fade صفحه با `fade_in` و QGraphicsOpacityEffect؛ اسلاید توست در `Toast.show_message` (widgets.py:1110-1126، 18px و 220ms)؛ اسکرول افقی با QPropertyAnimation روی scrollbar (widgets.py:702-715). fixed.
- محافظ طول عمر: `async_util.py:24-35` استثنای RuntimeError با متن «already deleted» را بی صدا رد می کند؛ `_stop_safely` (widgets.py:68-75) `stop()` را در try/except دارد؛ `fade_in` هم try/except RuntimeError دارد. در اجرای smoke v0.3.5 هیچ known issue یا استثنایی ثبت نشد (errors خالی در summary.json). fixed.
- نکته برابری: جهت چرخش هاور در RTL منفی است (`-1.2 if rtl else 1.2`، widgets.py:552) در حالی که سند `LAUNCHER-SITE-TOKEN-PARITY-FA` جهت سایت را «همیشه +1.2 درجه» ثبت کرده؛ اگر عمدی است در سند بیاید. P2 (تأییدنشده).

### ۲.۵ مسیر عکس ها

- `ui/cover_loader.py`: `STEAM_CDN = https://shared.steamstatic.com/store_item_assets/steam/apps` برابر `steamArt.ts:20`؛ اسلات ها: cover `library_600x900_2x.jpg`، capsule `capsule_616x353.jpg`، header `header.jpg`، hero `library_hero_2x.jpg`، logo `logo.png`؛ همه برابر `steamArtUrl` سایت.
- `SGDB_FALLBACK` هفت appid (6900، 2129530، 3241660، 381840، 3654560، 3768760، 3796990، 4084710، 4150720) با همان آدرس ها در `steamArt.ts:40-77`.
- `MEDIA_HOST = media.cypressgames.ir` برابر `MEDIA_CDN` سایت و `isMediaArt`.
- ترتیب `card_cover_urls` (اول media، بعد Steam cover، بعد cover ذخیره شده) مثل `cardCover` سایت است؛ `steam_art_urls` چند fallback اضافه دارد (library_600x900.jpg، header، cdn.cloudflare) که در سایت نیست ولی فقط fallback است.
- وضعیت: fixed.

### ۲.۶ لایسنس

- سمت لانچر: `ritro_launcher/license.py` فایل کوچک `.ritro-license.json` کنار exe می نویسد (license_id، token، slug، title، steam_appid، account، issued_at)، `activate` به `POST /api/launcher/licenses/activate` می زند؛ نوار اجرا دکمه «فعال سازی لایسنس» یا نشان «لایسنس ریترو» دارد (steam_game.py:62-68)؛ ردیف «لایسنس ریترو» در مشخصات و نشان کنار نام بازی در سایدبار کتابخانه.
- تست واقعی لایسنس انجام نشد (API آفلاین).
- **بلوکر P1: مسیر سمت سرور وجود ندارد.** در بک اند همین ریپو (`Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/api/`) تنها router های launcher این ها هستند: `launcher_social.py:46` با prefix `/api/launcher` و `launcher_library.py:32` با prefix `/api/launcher`؛ grep برای `licen` در app/api فقط `rp_shop.py` را می دهد. پس دکمه فعال سازی الان 404 می گیرد و `_error_from` (api.py:47-63) متن detail («Not Found») را عینا برمی گرداند؛ یعنی توست «لایسنس فعال نشد: Not Found» با متن انگلیسی. تا آماده شدن سمت سرور (کار ۲۰:۴۵ برای Rtx2222: pals-rtx-license-model) یا دکمه پنهان شود یا پیام «به زودی» بگیرد.
- نکته: docstring می گوید site/mobile می توانند همان license id را verify کنند، ولی هیچ endpoint بازبینی در کد نیست (تأییدنشده که روی سرور هست یا نه).

### ۲.۷ ورود سریع از سایت

- `pages/account.py:76` آدرس `{base}/login?next=ritro://login` را با QDesktopServices در مرورگر باز می کند؛ `ui/main_window.py:410-430` آدرس `ritro://login?token=...&cookie=...` را می گیرد و توکن را ذخیره می کند؛ `installer/installer.iss:48-52` پروتکل `ritro` را در رجیستری ثبت می کند.
- **P1: سمت سایت مسیری برای این کار نیست.** در `frontend/src/routes` مسیر `login` وجود ندارد (چیزها: auth، account، ...) و در کل فرانت و بک اند هیچ کدی `ritro://` یا پارامتر `next` را مدیریت نمی کند (grep خالی بجز لانچر). پس دکمه اصلی «ورود سریع از سایت» الان به صفحه 404 سایت می رسد. باید در سایت یک route/redirect برای `/login` با پارامتر `next` که به `ritro://login?token=...` برگردد اضافه شود، یا لانچر به مسیر موجود `/auth` با همان برگشت لینک بدهد.

---

## ۳) پوشش موارد P0/P1 دور ۲

| # | مورد دور ۲ | وضعیت | شاهد | اولویت |
|---|---|---|---|---|
| L1 | ریشه RTL | partially | بخش ۲.۳: ویجت ها fixed، متن painted کارت هنوز چپ است (widgets.py:567). | P1 |
| L2 | توست خطای خام | fixed | `api.py:25` (`OFFLINE_MSG` کوتاه) و `api.py:38-45` (`friendly_error`: حداکثر 160 کاراکتر، بدون خط جدید، فیلتر connectionpool/winerror/traceback). در 06-account، 07-settings و 08-minecraft توست «خطا: به سرور وصل نشدیم؛ اتصال یا آدرس سایت را چک کن.» است. | P0 |
| L5 | مربع tofu به جای «⋯» | fixed | `steam_chrome.py:105-113`: دکمه view آیکون `icons/more.png` را می گیرد (`Launcher/assets/icons/more.png` هست؛ پوشه menus نیست، fallback درست کار می کند) و متن «نما» فقط اگر آیکون نباشد. در 01-store سه مربع رندر شده. | P1 |
| L6 | کادر جستجو | fixed | `steam_chrome.py:117-124`: `setFixedHeight(32)`، `setMinimumWidth(260)`، placeholder «جستجو…» (i18n.py:26). در همه اسکرین شات ها کامل دیده می شود. | P1 |
| L7 | ناوبری تکراری | fixed | `steam_chrome.py:72` TABS فقط چهار تب store/library/friends/shop دارد؛ حساب و تنظیمات در منوی برند هستند (خط 138-139)؛ تب «ورود به حساب» حذف شد و فقط دکمه حساب بالای نوار ماند (06-account). | P1 |
| L14 | دکمه همگام سازی بریده | fixed | `steam_library.py:84-85` دو دکمه زیر هم با متن کوتاه «اسکن سیستم» و «همگام سازی» (i18n library.scan_short/sync_short)؛ 02-library کامل نشان می دهد. | P1 |
| L17 | کارت کتابخانه در لبه چپ | fixed | گرید از راست شروع می شود (CardGrid._align برابر AlignTop|AlignLeft، widgets.py:645). | P1 |
| L22 | ستون چت روی تایل | fixed | `friends.py:187-210`: ستون وسط QFrame با objectName panel و chat_view روی `#0d0d0d`؛ در 04-friends تایل از پشت ستون وسط دیده نمی شود. | P1 |
| L23 | placeholder و دکمه یکی | fixed | i18n.py:141-143 و 241: «کد اتاق» / «عضویت»، «کد اتاق صوتی» / «شروع تماس صوتی». نکته کوچک: placeholder فیلد صوتی هنوز عین عنوانش است (P2). | P1 |
| L27 | عنوان و متن فروشگاه RP | partially | عنوان راست شد (05-shop)؛ متن «برای خرید RP وارد حساب شو» هنوز دو خط است و «شو» تنها در خط دوم می افتد. P2. | P1 |
| L29 | لیبل های فرم حساب | fixed | 06-account: «نام کاربری یا ایمیل»، «رمز عبور»، «یا با توکن API» راست و بالای input. | P1 |
| L30 | دو «ورود به حساب» | fixed | فقط دکمه بالای نوار مانده (نگاه L7). | P1 |
| L32 | «رنگ لهجه» | fixed | i18n.py:170 «رنگ تأکید» و settings.accent. | P1 |
| L33 | عنوان بخش های تنظیمات | fixed | 07-settings: «عمومی»، «ظاهر»، «زبان»، «اتصال ها» راست. | P1 |
| L41 | 39 کلید با نیم فاصله | fixed | در `i18n.py` (37677 کاراکتر) تعداد U+200C صفر است. نکته P2: جای نیم فاصله، فاصله گذاشته شده: «محبوب ها»، «همگام سازی»، «پیام رسان»، «اچیومنت ها»، «اتصال ها»، «پیش فرض»، «فعال سازی»؛ واژه نامه UI-TEXT-FA شکل چسبیده (محبوبها، پیامرسان، همگامسازی) را می خواست. | P1 |
| F1، F2، F5، T1، T2 | بخش ۱ | بالا | بالا | بالا |

---

## ۴) موارد P2 باز و تازه

| # | مورد | وضعیت | شاهد |
|---|---|---|---|
| L8 | letter-spacing تب ها | fixed | navTab در `steam_chrome.py` دیگر letter-spacing ندارد. |
| L9 | حالت فعال back/forward | still open | پیکسل های ناحیه دو فلش در 01-store (غیرفعال) و 07-settings (بعد از ناوبری) دقیقا یکی است (اختلاف 0)؛ حالت فعال و غیرفعال بصری فرقی ندارد. |
| L11 | h1 فروشگاه | fixed | `store.py:150` عنوان «فروشگاه» با کلاس h1؛ 01-store راست. |
| L12 | متن «در حال گرفتن فهرست» چپ | fixed | اندازه پیکسلی در 01-store: x=1204..1334. |
| L13 | «فارسی ساز» | fixed | i18n.py:34 «فارسیساز»؛ در چیپ های 01-store. |
| L15 | تکرار «کتابخانه» | fixed | سایدبار فقط یک h2 «کتابخانه» دارد (steam_library.py:75)؛ تیتر محتوا نام تب فعال است. |
| L16 | شکل شمارش تب ها | fixed | `steam_library.py:104`: «نصب شده 1» بدون پرانتز (02-library). |
| L18 | تکرار kind روی کارت | fixed | 02-library: محل کاور فقط «RITRO» دارد؛ «بازی» روی کارت نیست. |
| L20 | تکرار زمان بازی | still open | `steam_game.py:75` («زمان بازی: …» در نوار اجرا) و `steam_game.py:82` (ردیف مشخصات) هر دو؛ 03-game. |
| L24 | عنوان ستون های دوستان | fixed | 04-friends: «اتاق بازی»، «کد اتاق صوتی»، «شبکه مجازی (ZeroTier)» راست. |
| L25 | فیلد کد دوستی و متن ورود | fixed | فیلد کوتاه «کد دوستی» و دکمه «ورود به حساب» تمام عرض زیرش (04-friends). |
| L28 | تفکیک خطای شبکه از خالی بودن فروشگاه | still open | `shop.py:49` در خطا فقط toast می دهد و `shop.py:69` متن «آیتمی در فروشگاه نیست.» می ماند؛ 05-shop هر دو را همزمان نشان می دهد. |
| L34 | فاصله چک باکس از لیبل | fixed (گزینه دوم) | چک باکس در لبه شروع ستون کنترل نشسته (x=682..699، هم تراز لبه راست input ها در x=700؛ 07-settings)؛ فاصله تا لیبل حدود 245px است که هنوز زیاد است ولی طبق گزینه دوم گزارش. |
| L35 | نمایش مسیر پوشه دانلود | still open | فیلد RTL است و ابتدای مسیر بریده می شود: «Data\Local\Temp\ritro-smoke-p7eylpcq\downloads» (07-settings). |
| L38 | رنگ نسخه در نوار پایین | fixed | `steam_chrome.py` (Dock) نسخه را با کلاس «muted» (#9a9a9a) می گیرد نه «faint». نسبت کنتراست با محاسبه روشنایی روی #0b0b0b حدود 7:1 است (محاسبه از توکن، نه اندازه گیری از تصویر). |
| L40 | ارقام | partially | «نصب شده 1» و «زمان بازی: ۱ ساعت و ۳۰ دقیقه» هنوز دو شکل دارند؛ در 03-game زمان فارسی، نسخه و PC لاتین. |
| L42-L44 | «عمومی»، «ویش لیست»، «کازمتیک» | ok | بدون تغییر، مطابق واژه نامه. |
| جدید | «1» تنها کنار «کتابخانه» | P2 | `steam_library.py:76` و 95: `status_lbl` تعداد نصب ها را بدون برچسب کنار h2 سایدبار نشان می دهد (02-library). |
| جدید | فاصله لیبل و مقدار در مشخصات بازی | P2 | 03-game: مقدار در x حدود 440 و لیبل در x حدود 1240؛ در پنجره عریض تر فاصله بیشتر می شود. |
| جدید | رنگ های سواچ لهجه | P2 | بخش ۲.۲. |
| جدید | ارتفاع فونت پایه و شفافیت کاشی | P2 | بخش ۲.۲ (14px در برابر 15px؛ 0.42 در برابر 0.40). |

---

## ۵) فهرست اولویت دار

P0: هیچ موردی از دور ۲ باقی نمانده است.

P1:
- L1 باقیمانده: متن painted کارت در RTL چپ است (`widgets.py:567`)؛ در 02-library عنوان از x=857 (لبه چپ کارت) شروع می شود.
- T2: نوار روشن لبه راست کاشی در `bg-tile.jpg` (سایت و لانچر یک فایل دارند)؛ ستون های عمودی هر 128px در اسکرین شات های 01، 05 و 08.
- لایسنس: مسیر `/api/launcher/licenses` در بک اند نیست؛ دکمه «فعال سازی لایسنس» 404 می دهد و متن انگلیسی «Not Found» در توست می آید.
- ورود سریع از سایت: سایت `/login` و پشتیبانی `ritro://` را ندارد؛ دکمه به 404 می رسد.

P2: F3، F6 (برگشت VERSION به ritro-v5 با sync)، T3، T4، سواچ لهجه، font-size 14/15، TILE_OPACITY، جهت تیلت در RTL، shop grid alignment و DockItem، L9، L20، L23 (placeholder صوتی)، L27 (شکست خط)، L28، L35، L40، «1» تنها در سایدبار، فاصله لیبل/مقدار مشخصات، و فاصله گذاری ترکیب ها بعد از حذف نیم فاصله.

---

## ۶) چیزهایی که بررسی نشد

- اجرای واقعی لانچر روی ویندوز و پنجره 1100x720؛ فقط اسکرین شات offscreen 1360x880 با API آفلاین.
- توست واقعی برای خطای لایسنس (بدون سرور؛ متن «Not Found» از `_error_from` استنتاج شد).
- باز شدن واقعی `https://ritrohub.ir/login?next=ritro://login` در مرورگر؛ نبود route و نبود `ritro://` از کد تشخیص داده شد، نه از درخواست زنده.
- رندر سایت در مرورگر واقعی برای صفحه 404 و کاشی 128px (فقط کد و تصویر خود کاشی).
- سرویس EOS تغییر نکرده و در این دور بازبینی نشد.
- endpoint بازبینی لایسنس در صورت وجود بیرون از این ریپو (سرور) دیده نشد.
