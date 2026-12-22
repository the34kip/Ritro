# ریلیز ۱۰۳ - پست دستی کانال تلگرام و همگام‌سازی ربات روی سرور خارجی

## پست دستی در کانال (پنل مالک، بخش «پست خودکار کانال تلگرام»)
- بخش تازه «پست دستی در کانال» در `/admin/owner`: متن، عکس اختیاری (آدرس https یا مسیر خود سایت) و دکمه‌های شیشه‌ای با عنوان و یکی از سه نوع لینک (`url`)، کالبک (`callback_data`) یا کپی متن (`copy_text`)؛ شماره ردیف اختیاری دکمه‌ها را کنار هم می‌چیند (حداکثر ۸ در ردیف، ۱۰۰ دکمه).
- پیش‌نمایش زنده با پس‌زمینه سیاه، گوشه صاف و بدون کادر؛ دکمه «فرستادن به @Ritro_peak» پست را با همان توکن و پروکسی پست خودکار همین حالا به کانال می‌فرستد (پست‌های خودکار و صف `telegram_outbox` دست نمی‌خورند).
- اگر تلگرام عکس را نپذیرد، پست متنی با همان دکمه‌ها می‌رود. متن با عکس تا ۱۰۲۴ حرف و بدون عکس تا ۴۰۹۶ حرف.
- منطق خالص در `app/services/channel_compose.py`؛ فرستادن و تاریخچه (آخرین ۱۵ پست در `app_settings` کلید `telegram_custom_history`) در `telegram_channel.send_custom_post`.
- مسیرها (فقط مالک): `GET /api/admin/owner/telegram/custom-posts` و `POST /api/admin/owner/telegram/custom-post` (در لاگ رویدادها با `owner.telegram_custom_post` ثبت می‌شود).

## همگام‌سازی ربات روی سرور خارجی
- `POST /api/bot/sync` با کلید در `Authorization: Bearer <key>` یا `X-Ritro-Sync-Key`؛ کلید فقط با sha256 و ۸ حرف اول در `app_settings` ذخیره می‌شود. ساخت کلید در پنل: `POST /api/admin/owner/telegram/bot-sync/key` و وضعیت: `GET /api/admin/owner/telegram/bot-sync` (نشانی، پیشوند کلید، آخرین همگام‌سازی).
- هر فراخوانی یک رفت‌وبرگشت است: ربات پست‌های آرشیو و کتابخانه تلگرامش را می‌فرستد و ایندکس آرشیو کامل، کتابخانه ادغام‌شده و فهرست فارسی‌سازهای منتشرشده را می‌گیرد. ادغام کتابخانه با `file_id` و `added_at` تازه‌تر؛ ایندکس در همان `data/rit_bot_index.json` سایت.
- سمت ربات: `rit_bot.sync_with_site` / `apply_sync_response` / `build_sync_payload` / `start_sync_thread`؛ نخ همگام‌سازی داخل `run_poll_loop` هر `RIT_SYNC_INTERVAL` ثانیه (پیش‌فرض ۳۰۰) و گزینه `python -m app.tools.run_rit_bot --sync`. بدون دیتابیس هم کار می‌کند: پاسخ‌های سایت (`listings`) در `data/rit_bot_site_library.json` کش می‌شود و `search_site(None, …)` از آن جواب می‌دهد؛ اگر باز کردن نشست دیتابیس شکست بخورد، آپدیت‌ها با `db=None` پردازش می‌شوند.
- `.env` سرور خارجی: `RIT_SYNC_URL=https://ritrohub.ir/api/bot/sync`، `RIT_SYNC_KEY=…`، `RIT_SYNC_INTERVAL=300` (اختیاری `RIT_SYNC_LISTINGS_FILE`). در `.env.example` و `docs/RIT_BOT_SYNC_FA.md` مستند شده.
- بدون مهاجرت alembic؛ همه چیز روی `app_settings` و فایل‌های داده موجود است.

## بررسی‌ها
- `python3 tests/test_channel_compose_pure.py` — ۲۰ تست پاس شد.
- `python3 tests/test_bot_sync_pure.py` — ۹ تست پاس شد.
- `python3 tests/test_rit_bot_pure.py` — ۱۵۳ تست قبلی پاس شد؛ `tests/test_channel_caption_pure.py` — ۱۳ تست پاس شد.
- `python3 -m py_compile` روی همه فایل‌های تغییریافته.
- تست زنده تلگرام و سرور خارجی اجرا نشد (نیاز به توکن/کلید واقعی).
