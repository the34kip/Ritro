# لایه ریترو در لانچر (Ritro layer)

تاریخ: 2026-12-26
ماژول: `LauncherQt/ritro_launcher/ritro_layer.py`
تست ها: `LauncherQt/tests/test_ritro_layer.py`

## چیست

وقتی یک بازی نصب یا اضافه میشود، لانچر یک لایه یکپارچه داخل پوشه بازی مینویسد تا:

1. بازی با حساب ریترو اجرا شود (Goldberg Steam emulator).
2. زبان بازی روی جای خالی روسی تنظیم شود که فارسیساز آن را پر کرده؛ در لانچر نام این جایگاه «پارسی» است.
3. بسته فارسیساز سازگار به صورت خودکار داخل پوشه بازی نصب شود و فایل های قبلی پشتیبان گرفته شوند.
4. اچیومنت هایی که Goldberg برای بازی ثبت میکند در پایان اجرا به حساب ریترو فرستاده شوند.

## فایل هایی که در پوشه بازی نوشته میشود

- `steam_appid.txt` (ریشه بازی) و `steam_settings/steam_appid.txt` اگر appid معلوم باشد.
- `steam_settings/account_name.txt`, `force_account_name.txt`, `account_id.txt`, `user_steam_id.txt`, `force_steamid.txt`, و در صورت وجود آواتار `avatar.png`.
- `steam_settings/force_language.txt` و `steam_settings/language.txt` با مقدار `russian` (جایگاه «پارسی»).
- `steam_settings/configs.user.ini`: کلید قدیمی `AccountName` و بخش جدید `[user::general]` با `account_name`، `account_steamid` و `language=russian`؛ خطوط قبلی فایل حفظ میشوند.
- فایل های بسته فارسیساز با همان مسیر نسبی داخل بازی.
- `.ritro-layer/manifest.json` (شرح کارهای انجام شده) و `.ritro-layer/backup/` (نسخه قبلی هر فایلی که بازنویسی شده).

## فایل های Goldberg

فایل های باینری Goldberg (`steam_api.dll`, `steam_api64.dll` و مشابه) در مخزن همراه لانچر نیستند. ماژول آن ها را فقط وقتی کپی میکند که یک بسته Goldberg در یکی از این جاها باشد:

- متغیر محیطی `RITRO_GOLDBERG_DIR`
- پوشه `%APPDATA%/RitroLauncher/goldberg`
- پوشه `assets/goldberg` کنار لانچر

اگر بازی خودش Goldberg دارد (یا پوشه `steam_settings` دارد)، تنظیمات روی همان نوشته میشود. اگر هیچ بسته ای نباشد، فقط `steam_settings` نوشته میشود و در نتیجه گزارش میشود (`settings-written`). بازی های با منبع `steam` هرگز دست نمیخورند (`skipped-steam`) طبق قانون بازی های آنلاین استیم.

## فارسیساز خودکار

- بعد از نصب بازی از لانچر، لانچر در بین لیستینگ های `localization` سایت دنبال فارسیسازی میگردد که نامش با نام بازی بخواند (مثلا «فارسیساز Deadlock» برای Deadlock)، کوچک ترین نسخه را دانلود و مثل مود نصب میکند.
- بعد از نصب دستی یک لیستینگ فارسیساز (mode=mod در صفحه جزئیات)، زبان «پارسی» فعال و در manifest ثبت میشود.
- اگر بازی از اسکن سیستم اضافه شود، فقط تنظیمات لایه (هویت و زبان) نوشته میشود و دانلود فارسیساز انجام نمیشود.

## برگرداندن لایه

`revert_ritro_layer(game_dir)` همه فایل های اضافه شده را پاک میکند، فایل های بازنویسی شده را از backup برمیگرداند و پوشه `.ritro-layer` را حذف میکند.

## اتصال در لانچر

- بعد از نصب بازی در صفحه جزئیات: `ritro_layer.apply_after_install` (با نصب خودکار فارسیساز).
- هنگام Play در هر دو صفحه بازی: `ritro_layer.prepare_for_launch` (بدون شبکه).
- بعد از اسکن و اضافه شدن بازی جدید: `ritro_layer.prepare_for_launch`.
- بعد از خروج بازی: `ritro_layer.sync_achievements_for` برای ارسال اچیومنت ها به حساب.

## وضعیت تست

- تست های واحد `tests/test_ritro_layer.py`: همه در سندباکس پایتون اجرا و پاس شدند (نوشتن تنظیمات، جایگاه روسی، کپی بسته Goldberg و بازگردانی، نصب فارسیساز از زیپ با backup و revert، تطبیق نام فارسیساز، sync اچیومنت).
- تست واقعی روی ویندوز با یک بازی نصب شده و Goldberg واقعی و بازی استیم هنوز انجام نشده (در بیلد ویندوز و اجرای دستی باید دید).
