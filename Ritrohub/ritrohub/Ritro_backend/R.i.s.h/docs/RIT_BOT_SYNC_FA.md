# ریلیز ۱۰۳ - پست دستی کانال و همگام‌سازی ربات روی سرور خارجی

این سند دو بخش تازه را توضیح می‌دهد: پست دستی در کانال تلگرام از پنل مالک، و همگام‌سازی
ربات ریت روی سرور خارج از ایران با سرور سایت. هیچ مهاجرت (alembic) لازم نیست؛ هر دو بخش
از جدول `app_settings` و فایل‌های دادهٔ موجود استفاده می‌کنند.

## ۱) پست دستی در کانال (`/admin/owner`)

در بخش «پست خودکار کانال تلگرام» صفحهٔ `/admin/owner` یک بخش تازه «پست دستی در کانال»
اضافه شده است:

- متن پست (با عکس حداکثر ۱۰۲۴ حرف، بدون عکس حداکثر ۴۰۹۶ حرف)؛
- آدرس عکس اختیاری (`https://…` یا مسیر خود سایت مثل `/assets/…` که مطلق می‌شود)؛
- دکمه‌های شیشه‌ای (inline buttons) زیر پست: هر دکمه یک «عنوان» و یکی از سه نوع:
  - `url` — لینک (http/https/tg/mailto؛ لینک‌های wa.me و t.me هم همین‌جا هستند)،
  - `callback_data` — کالبک (پاسخ را رباتی که توکنش را دارد می‌دهد)،
  - `copy_text` — با یک لمس متن را کپی می‌کند؛
  - فیلد اختیاری «ردیف»: دکمه‌هایی که یک شماره ردیف دارند کنار هم در یک ردیف می‌نشینند،
    خالی یعنی هر دکمه ردیف خودش (حداکثر ۸ دکمه در ردیف و ۱۰۰ دکمه در کل)؛
- پیش‌نمایش زنده همان چیزی که ساخته می‌شود (پس‌زمینه سیاه، گوشهٔ صاف، بدون کادر)؛
- دکمهٔ «فرستادن به @Ritro_peak» که با همان توکن و پروکسی ربات پست خودکار (از تنظیمات همین
  کارت) پست را همین حالا به کانال می‌فرستد. پست‌های خودکار مطلب‌ها و صف `telegram_outbox`
  دست نمی‌خورند.

مسیرهای API (فقط مالک):

- `GET  /api/admin/owner/telegram/custom-posts` → `{"channel": "@…", "recent": [...]}`؛
- `POST /api/admin/owner/telegram/custom-post` با بدنه:

```json
{
  "text": "متن پست",
  "image_url": "https://ritrohub.ir/assets/cover.webp",
  "buttons": [
    {"text": "باز کردن در ریترو", "url": "https://ritrohub.ir", "row": 0},
    {"text": "واتساپ", "url": "https://wa.me/989121234567", "row": 0},
    {"text": "کپی کد", "copy_text": "RITRO"}
  ]
}
```

پاسخ: `{"ok": true, "error": "", "message_id": 123, "channel": "@Ritro_peak", "recent": [...]}`.
اگر عکس را تلگرام نپذیرد، پست متنی با همان دکمه‌ها می‌رود (همان قانون پست خودکار). هر ارسال
در `app_settings` با کلید `telegram_custom_history` (آخرین ۱۵ پست) و در لاگ رویدادها ثبت
می‌شود.

- `GET  /api/admin/owner/telegram/bot-sync` → `{"url", "has_key", "key_prefix", "last"}`؛
- `POST /api/admin/owner/telegram/bot-sync/key` → کلید تازه می‌سازد و یک بار برمی‌گرداند
  (`key`). فقط sha256 و ۸ حرف اول کلید در سرور نگه داشته می‌شود؛ با ساخت کلید تازه، کلید
  قبلی باطل می‌شد.

## ۲) همگام‌سازی با سرور خارجی ربات

### آنچه سرور ربات (`build68` روی سرور خارجی) لازم دارد

ربات روی سرور خارجی به دیتابیس نیاز ندارد. مقادیر `.env`:

```
RIT_BOT_TOKEN=<توکن ربات>
RIT_BOT_ENABLED=1
RIT_BOT_LIBRARY_CHAT=<کانال کتابخانه>
RIT_SYNC_URL=https://ritrohub.ir/api/bot/sync
RIT_SYNC_KEY=<کلید از /admin/owner → همگام‌سازی ربات>
RIT_SYNC_INTERVAL=300
```

اختیاری: `RIT_SYNC_LISTINGS_FILE` (مسیر فایل کش فهرست فارسی‌سازها)، `RIT_BOT_INDEX_FILE`
(مسیر فایل ایندکس آرشیو)، `RIT_BOT_LIBRARY_FILE` (مسیر فایل کتابخانه).

با پر بودن `RIT_SYNC_URL` و `RIT_SYNC_KEY`، کنار پولینگ یک نخ پس‌زمینه هر
`RIT_SYNC_INTERVAL` ثانیه (حداقل ۳۰) همگام‌سازی می‌کند. برای یک همگام‌سازی دستی:

```
python -m app.tools.run_rit_bot --sync
```

### قرارداد `POST /api/bot/sync`

احراز هویت: هدر `Authorization: Bearer <RIT_SYNC_KEY>` یا `X-Ritro-Sync-Key: <key>`.
کلید نادرست → `401`. محدودیت ۱۲۰ درخواست در دقیقه. همهٔ فیلدهای بدنه اختیاری‌اند.

درخواست (آنچه ربات می‌فرستد):

```json
{
  "bot": "rit",
  "since": 0,
  "archive": [
    {"id": 129, "url": "https://t.me/Archatech_farsisaz/129", "text": "…",
     "file": true, "channel": "Archatech_farsisaz"}
  ],
  "library": [
    {"file_id": "BQAC…", "file_name": "GTA-V-fa.zip", "caption": "…",
     "names": ["GTA V"], "chat_id": -100…, "message_id": 12,
     "kind": "application/zip", "added_at": 1700000000}
  ]
}
```

- `archive`: حداکثر ۵۰۰۰ پست؛ در ایندکس سرور (`data/rit_bot_index.json`) با `url` یکتا
  ادغام می‌شوند (کانال از فیلد `channel` یا از لینک `t.me/<channel>/<id>` خوانده می‌شود).
- `library`: حداکثر ۲۰۰۰ ردیف؛ با `file_id` ادغام می‌شود، ردیفی که `added_at` تازه‌تر دارد
  برنده است (سقف ۲۰۰۰ ردیف)، در `app_settings` با کلید `rit_bot_library`.

پاسخ (آنچه سایت برمی‌گرداند):

```json
{
  "ok": true,
  "server_time": 1766000000.0,
  "archive": {"version": 1, "updated_at": 1766000000.0,
              "channels": {"Archatech_farsisaz": {"fetched_at": 0.0, "checked_at": 0.0,
                                                   "error": "", "posts": [...]}}},
  "library": {"updated_at": 1766000000.0, "items": [...]},
  "listings": [{"id": 5, "title": "فارسی ساز GTA V", "tags": ["Action"], "game": "GTA V",
                "size": "۲۴ مگابایت", "url": "https://ritrohub.ir/GTA-V/Localization/5",
                "kind": "localization"}],
  "stats": {"archive_in": 0, "archive_out": 42, "library_in": 0, "library_out": 3,
            "listings": 12}
}
```

ربات پاسخ را این‌طور به کار می‌بندد (`app.services.rit_bot.sync_with_site`):

- `archive.channels[*].posts` → در ایندکس محلی ادغام و ذخیره می‌شود (`RIT_BOT_INDEX_FILE`)؛
- `library.items` → در کتابخانهٔ محلی ادغام می‌شود (`RIT_BOT_LIBRARY_FILE`)؛
- `listings` → در `data/rit_bot_site_library.json` ذخیره می‌شود و وقتی دیتابیسی نباشد،
  `search_site(None, …)` از همین فهرست جواب می‌دهد.

نمونهٔ آزمایش با curl (کلید را از پنل بگیر):

```
curl -X POST https://ritrohub.ir/api/bot/sync \
  -H "Authorization: Bearer <RIT_SYNC_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"bot":"rit","archive":[],"library":[]}'
```

### چه فایل‌هایی در بستهٔ سورس ربات باید باشند

همهٔ کد لازم در `app/services/rit_bot.py`، `app/services/archive_search.py` و
`app/services/channel_compose.py` (فقط برای سمت سایت) است؛ کلاینت همگام‌سازی در
`rit_bot.py` فقط از کتابخانهٔ استاندارد پایتون استفاده می‌کند و به `fastapi`/`sqlalchemy`
نیاز ندارد (`sync_with_site`, `apply_sync_response`, `build_sync_payload`,
`start_sync_thread`). برای سرور خارجی فایل‌های `app/services/rit_bot.py`،
`app/services/archive_search.py`، `app/tools/run_rit_bot.py` و `app/services/channel_caption.py`
کافی است؛ `.env.example` هم متغیرهای `RIT_SYNC_*` را دارد. دستور `--sync` در
`app/tools/run_rit_bot.py` اضافه شده است.

## بررسی‌ها

- `python3 tests/test_channel_compose_pure.py` — ۲۰ تست (متن، دکمه‌ها، پیش‌نمایش،
  فرستادن و بازگشت از عکس خراب به متن)؛
- `python3 tests/test_bot_sync_pure.py` — ۹ تست (کلید، ادغام کتابخانه، اعمال پاسخ همگام‌سازی
  روی ایندکس/کتابخانه/فهرست، هدر Bearer و پنهان ماندن کلید در خطا)؛
- `python3 tests/test_rit_bot_pure.py` — ۱۵۳ تست قبلی بدون تغییر پاس شد؛
- `python3 tests/test_channel_caption_pure.py` — ۱۳ تست قبلی پاس شد؛
- `python3 -m py_compile` روی همهٔ فایل‌های تغییریافته.
