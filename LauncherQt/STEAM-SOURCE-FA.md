# منابع مستقیم Steam برای UI لانچر Qt

این پاس UI لانچر Qt (v0.3.6) از روی سورس خود Steam کپی شد، نه بازطراحی ذهنی.

## SteamTracking (ClientExtracted/steamui/css/ui.css)

منبع: `https://github.com/SteamTracking/SteamTracking` شاخه `master`، فایل `ClientExtracted/steamui/css/ui.css` (۲٫۱ مگابایت). سلکتورها عیناً در `LauncherQt/ritro_launcher/ui/steam_ui.py` مستند شده‌اند:

| سلکتور Steam | مقدار کپی‌شده | کجای لانچر |
|---|---|---|
| `.kazAfamIakw-` | سایدبار ۳۲۰px، padding 32px 16px، border-inline 1px #ffffff14 | `steam_library.py` + `STEAM_LIBRARY_SIDEBAR_W/PAD` |
| `.S5lyNLyIyDg-` | آیتم سایدبار: padding 14px 18px، font 18px/500، margin-bottom 6px، رنگ #ffffffa6، هاور #ffffff12، فعال #ffffff21، transition 0.15s | `SteamSideItem` |
| `._34iXUofWgGw-` | پس‌زمینه آیتم فعال #ffffff21 | `SteamSideItem` |
| `.yw5HCqvYFNw-` / `.uXHcrpEW11k-` / `._2pEfNHw1jpQ-` | آیکون ۱۶px + برچسب ریز ۱۲px/700 | `SteamGameRow` (آیکون ۱۶px کنار بازی‌ها در لیست سایدبار) |
| `.QNxOM2pwDjk-` | هاور کاشی: `scale(1.02)`، transition 0.3s cubic-bezier(0.16,0.86,0.43,0.99) | `SteamCard` / `SteamCapsuleCard` (۳۰۰ms، OutCubic) |
| `.zYX3D27Vovg-` | گرید کپسول: gap 12px | `SteamCardGrid` (`STEAM_GAP = 12`) |
| `.nHdn-Ea4zSg-` | صفحه Home کتابخانه: عنوان + زیرعنوان + شلف افقی، margin-bottom 20px | `SteamShelf` |
| `.jQDeazzGQps-` | کپسول شلف: width 320px؛ height = 320/1.6 = 200px؛ padding 12px | `SteamCapsuleCard` (`STEAM_SHELF_W/H`) |
| `.mxYjuHGbhZo-` | عنوان روی کپسول: 16px/500 | `SteamCapsuleCard` |
| `.G-LD8NIz4gI-` | gap شلف: 8px | `SteamShelf` |

رنگ‌ها و گوشه‌ها طبق قاعده مالک، مشکی/سفید و مربع (۰px) و فونت Estedad مانده‌اند؛ فقط ساختار، متریک‌ها، انیمیشن‌ها و آلفاهای هاور/فعال از Steam کپی شده است.

## AWNext (Achievement Watcher Next, LGPL-3.0)

- سورس: `https://github.com/Shirowwww/Achievement-Watcher-Next` (NOTICE و LGPL-3.0 از قبل در `Launcher/LICENSES/` و `Launcher/THIRD-PARTY-NOTICES.md` هست).
- آنچه در لانچر استفاده می‌شود: خواندن کش/فایل‌های اچیومنت گلدبرگ، CODEX، RUNE، OnlineFix و AWNext (`ritro_launcher/achievements.py` — از قبل پیاده است؛ این پاس تغییری در آن نداد).
- UIش Electron/JS است و مستقیم داخل PySide6 قابل کپی نبود؛ بخش UI این پاس طبق دستور مالک از `steamui/css/ui.css` بالا گرفته شد.

## تست بیلد ویندوز (build-launcher-qt.yml)

بعد از ساخت نصب‌کننده، همین ورک‌فلو حالا خود exe نصب‌شده را هم روی `windows-latest` تست می‌کند:
1. نصب سایلنت (`/VERYSILENT /DIR=...`)
2. اجرای `RitroLauncher-Qt.exe --self-test <dir>` (حالت offscreen، پیمایش همه صفحه‌ها + اسکرین‌شات + `summary.json`؛ کد خروج ۰)
3. اجرای عادی GUI و زنده ماندن ۱۰ ثانیه‌ای روی دسکتاپ
4. حذف نصب و بررسی پاک‌شدن exe
خروجی اسکرین‌شات‌ها به صورت artifact با نام `launcher-qt-exe-selftest` آپلود می‌شود.
