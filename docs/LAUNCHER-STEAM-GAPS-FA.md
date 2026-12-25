# لانچر Ritro در برابر Steam واقعی — گزارش شکاف و تغییرات اعمال‌شده

تاریخ: 2026-12-24 (20:45-21:00 تهران)، پاس دوم: 2026-12-25 03:10-03:4x تهران
روش: نصب و اجرای واقعی Steam روی ویندوز رانر GitHub Actions (windows-latest، دسکتاپ 1600x900). اسکرین‌شات‌ها در `docs/steam-ui-ref/` ذخیره شدند.
پاس دوم (v0.3.6): طبق دستور مالک UI مستقیم از `SteamTracking/SteamTracking` (`ClientExtracted/steamui/css/ui.css`) کپی شد — جزئیات سلکتورها در `LauncherQt/STEAM-SOURCE-FA.md`.

## چه چیزی واقعاً از Steam گرفته شد

- `SteamSetup.exe` (2,380,800 بایت) از CDN رسمی Valve دانلود و با `/S` نصب شد.
- Steam در اولین اجرا ۴ بار خودش را به‌روزرسانی کرد (پنجره‌های «Updating Steam… / Installing update…»؛ 01-t15s تا 13-t195s، حدود ۳ دقیقه) و بعد پنجره ورود باز شد.
- پنجره ورود واقعی: «Sign in to Steam» (حدود 630x390): پنل تیره (نزدیک #171a21)، لوگوی Valve + STEAM بالاچپ، دو ستون: فرم ورود سمت چپ (ACCOUNT NAME، PASSWORD، Remember me، دکمه آبی Sign in) و QR سمت راست (OR SIGN IN WITH QR)، لینک‌های Help / Create a Free Account پایین. عکس: `docs/steam-ui-ref/90-login+10s.png` تا `+40s` و `13-t195s.png`.
- **صفحه کتابخانه/فروشگاه/دیالوگ‌ها بدون حساب کاربری قابل مشاهده نیست** (ورود جلوی ادامه را می‌گیرد). پس مقایسه این بخش‌ها مستقیم از CSS خود استیم (SteamTracking steamui/css/ui.css) گرفته شد.
- ورک‌فلو `steam-ui-capture.yml` + اسکریپت `scripts/steam-ui-capture.ps1` در ریپو می‌ماند و هر وقت لازم شد دوباره اجرا می‌شود.

## لیست شکاف

| # | بخش | Steam | LauncherQt (v0.3.6) | وضعیت |
|---|-----|-------|----------------------|--------|
| 1 | نوار منوی بالا | 32px: منوهای Steam / View / Friends / Games / Help | 32px با RITRO + نما + دوستان/کتابخانه/تنظیمات، جستجو و حساب | انجام شد |
| 2 | نوار تب اصلی | 64px، تب‌های درشت (~20px) با خط زیرین 3px، فلش‌های عقب/جلو | 64px، 20px، خط 3px، هاور/فعال با انیمیشن ۱۵۰ms (`SteamTabButton`) | انجام شد |
| 3 | فروشگاه | ریل ستونی سمت چپ (~200px) | ریل 210px (خانه/جدیدترین/محبوب/امتیاز + دسته‌ها) | انجام شد |
| 4 | کتابخانه | سایدبار 320px (padding 32x16): Home، مجموعه‌ها، جستجو، لیست بازی‌ها با آیکون 16px؛ محتوای Home: شلف «بازی‌های اخیر» 320x200 | سایدبار 320px با همان ساختار؛ تب Home واقعی با شلف 320x200 + گرید همه بازی‌ها؛ آیکون 16px کنار هر بازی | انجام شد |
| 5 | نوار پایین | 40px: «+ Add a Game» / «Manage Downloads» / «Friends & Chat» | همان، آینه RTL | انجام شد |
| 6 | صفحه بازی | هیرو 360-450px با لوگوی بازی، Play 52px + چرخ‌دنده | هیرو 360 + لوگوی بازی روی هیرو (`SteamHeroBanner`)، Play 52px + دکمه چرخ‌دنده (ویژگی‌ها) + وضعیت ابر | انجام شد |
| 7 | کارت‌ها | کپسول کتابخانه ~220px؛ کارت ردیف فروشگاه 160-250px | گرید کتابخانه 220px (2:3) با gap 12px؛ ردیف فروشگاه 160px | انجام شد |
| 8 | فونت/فاصله | Motiva Sans؛ 12/14/20/24 | Estedad (طبق قاعده مالک) | طبق قاعده |
| 9 | گوشه/رنگ | گوشه 4px، آبی #1a9fff | مربع 0px، مشکی/سفید سایت | طبق قاعده |
| 10 | انیمیشن | هاور 150-200ms، تغییر تب ملایم، هاور کاشی scale 1.02 300ms | تب/آیتم سایدبار/ردیف بازی 150ms؛ کارت و کپسول scale 1.02 با 300ms | انجام شد |
| 11 | پنجره ورود | پنل تیره، UPPERCASE | فقط مرجع ثبت شد؛ ورود از طریق ritro:// است | مرجع |

## تغییرات پاس دوم (v0.3.6، کد)

- `LauncherQt/ritro_launcher/ui/steam_ui.py` (جدید): پورت مستقیم متریک‌های `steamui/css/ui.css` — `SteamTabButton` (64px، هاور/آندرلاین ۱۵۰ms)، `SteamSideItem` (padding 14x18، 18px/500، فعال #ffffff21)، `SteamGameRow` (آیکون 16px + عنوان، هاور #ffffff12)، `SteamCapsuleCard` (320x200)، `SteamShelf` (شلف Home با gap 8px)، `SteamCard`/`SteamCardGrid` (220px، gap 12px، هاور scale 1.02)، `SteamHeroBanner` (لوگوی بازی روی هیرو)، `logo_urls`/`icon_urls` و رشته‌های اضافه (`tr`).
- `LauncherQt/ritro_launcher/ui/steam_chrome.py`: تب‌ها با `SteamTabButton`؛ QSS سایدبار/دکمه چرخ‌دنده؛ ثابت‌های padding سایدبار.
- `LauncherQt/ritro_launcher/ui/pages/steam_library.py`: تب Home واقعی (شلف «بازی‌های اخیر» از روی playtime + گرید همه بازی‌ها)؛ سایدبار طبق استیم (خانه → مجموعه‌ها → جستجو → لیست با آیکون 16px)؛ گرید 220px.
- `LauncherQt/ritro_launcher/ui/pages/steam_game.py`: لوگوی بازی روی هیرو، دکمه چرخ‌دنده (دیالوگ ویژگی‌ها: مسیر، exe، appid، منبع، نسخه)، وضعیت ابر از روی `gamecfg.last_sync`.
- `LauncherQt/main.py`: حالت `--self-test <dir>` روی exe ساخته‌شده (پیمایش همه صفحه‌ها، اسکرین‌شات، `summary.json`، کد خروج).
- `.github/workflows/build-launcher-qt.yml`: بعد از ساخت نصب‌کننده، exe نصب‌شده روی رانر ویندوز تست می‌شود: نصب سایلنت، `--self-test`، اجرای عادی GUI (زنده ماندن ۱۰ ثانیه)، حذف نصب؛ اسکرین‌شات‌ها artifact می‌شوند.
- `LauncherQt/tests/test_ui_imports.py`: تست‌های قرارداد Steam UI و تب‌های کتابخانه.
- نسخه: `0.3.5` → `0.3.6`.

## قدم بعدی پیشنهادی

1. تست چشمی اسکرین‌شات‌های artifact (`launcher-qt-exe-selftest`) و تنظیم ریز فاصله‌ها.
2. اسکرین‌شات واقعی Store/Library استیم (با حساب) برای مقایسه مستقیم صفحه به صفحه.
3. صفحه فروشگاه: کپسول افقی استیم برای ردیف‌ها (به‌جای کاور 2:3).
