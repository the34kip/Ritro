# ریتروهب — نسخهٔ ۱۱۰: قابلیت‌های هاب

پنج بخشی که خواستی، همه روی `ritro/build68` و با همان تم مشکی/مربعی و کامپوننت‌های کارت موجود. همه بدون زیپ.

## ۱) «اگه اینو دوست داشتی» (توصیه‌گر)

- امتیازدهی خالص در `app/services/recommend.py`: تگ مشترک (بیشترین وزن؛ ژانرهای استیم هم تگ‌اند) ← رابطهٔ صریح بازی/مود (`game_listing_id`) ← شرکت/ناشر ← نوع (هم‌نوع وزن بیشتر، نوع مجاور کمتر) ← یک تای‌بریک کوچک بر پایهٔ امتیاز ستاره. هیچ نوشتنی در دیتابیس ندارد.
- در پاسخ صفحهٔ لیستینگ: `similar` (تا ۶ کارت، همان شکل کارت فید) و برگهٔ مستقل `GET /api/listings/{id}/similar?limit=`.
- فرانت: بخش «اگه اینو دوست داشتی» زیر «مرتبط‌ها» در `ListingPage.svelte` با همان `PortraitTile` و `tile-track`.
- استخر کاندیدها ۲۰۰ آیتم تازهٔ تأییدشده است، پس هزینه‌اش در هر بازدید صفحه یک کوئری + یک کوئری شرکت است.

## ۲) فیلترهای پیشرفتهٔ `/downloads`

- پارامترهای کوئری: `platform` (پیش‌فرض `win`؛ `win`/`windows`/`pc` همگی `pc` می‌شوند و فیلد برای اندروید/کنسول/مک/لینوکس هم آماده است)، `year_from`، `year_to`، `min_rating`، `size_min`، `size_max` (مگابایت) و مرتب‌سازی‌های تازهٔ `oldest`، `updated`، `downloads` در کنار قبلی‌ها.
- منطق خالص در `app/services/directory_filters.py`: پارس حجم فارسی/انگلیسی («۲۶ مگابایت»، «۱.۴ GB»)، بازهٔ سال روی `published_at` (با `created_at` جایگزین)، پلتفرم از خلاصهٔ نسخه‌ها (لیستینگ بدون نسخه = ویندوز).
- فیلتر پلتفرم/حجم مثل «برچسب» در پایتون روی پنجرهٔ اسکن اعمال می‌شود و بعد صفحه‌بندی، تا صفحهٔ خالی در حالی که آیتم هست پیش نیاید.
- فرانت: پنل «فیلترها» یک فرم پیشرفته گرفت (پلتفرم/سال از-تا/حداقل امتیاز/حجم از-تا)، چیپ‌های فیلتر فعال، دکمهٔ «پاک کردن» و گزینه‌های مرتب‌سازی تازه. پلتفرمِ غیر ویندوز در URL می‌ماند.

## ۳) صفحهٔ عمومی سازنده `/creator/{username}`

- `GET /api/creators/{username}` — شناسه یا `username` (حساس به بزرگی حروف نیست): مطالب تأییدشده (مالک یا ساخته‌شده از ارسال‌های تأییدشدهٔ همان حساب)، ارسال‌های تأییدشده و پروژه‌های گیت‌هاب تأییدشده. هیچ ایمیل/نقش/دستگاهی برنمی‌گردد.
- نام معرفی‌کننده در صفحهٔ لیستینگ حالا لینک همین صفحه است (`contributor_username` → `contributor_url` در پاسخ لیستینگ).
- صفحهٔ فرانت با کارت‌های ۲:۳، کارت‌های گیت‌هاب و فهرست ارسال‌ها؛ SEO و breadcrumb دارد.

## ۴) JSON API عمومی + RSS

- `GET /api/public/listings?limit=&kind=&page=` — صفحه‌بندی ساده، آدرس/کاور مطلق، ستاره، تاریخ‌ها، پرچم +۱۸ و AI.
- `GET /api/rss.xml` — RSS 2.0 از ۵۰ مورد آخر (تاریخ RFC 822 از `last_update_at`/`published_at`/`created_at`، با escape درست)؛ در ریشهٔ سایت هم `/rss.xml` سرو می‌شود و `<link rel="alternate">` در `app.html` و «خوراک RSS» در فوتر اضافه شد.
- ساخت XML خالص در `app/services/rss_feed.py` (تست با `ElementTree`).

## ۵) مجموعه‌های کاربران

- جدول‌های `collections` و `collection_listings` + مایگریشن `0080_collections` (تک‌هد، `0080 ← 0079_ai_content_flags`، با گاردِ وجود جدول).
- API در `app/api/collections.py`: فهرست عمومی، جزئیات، مجموعه‌های خودم، ساخت، ویرایش و حذف. هر حساب وارد‌شده می‌سازد؛ تأیید مدیر لازم نیست؛ فقط لیستینگ تأییدشده ذخیره و نمایش داده می‌شود؛ سقف ۵۰ آیتم؛ آدرس یکتا از اسم یا دستی (۸۰ حرف، تنها حرف/عدد/خط تیره).
- فرانت: `/collections` (ساخت + مجموعه‌های خودم + فهرست عمومی) و `/collections/[slug]` با کارت‌های ۲:۳؛ لینک در فوتر.

## فایل‌ها

- تازه: `app/services/directory_filters.py`، `app/services/recommend.py`، `app/services/rss_feed.py`، `app/services/user_collections.py`، `app/services/public_cards.py`، `app/api/public.py`، `app/api/collections.py`، `alembic/versions/0080_collections.py`، `tests/test_r110_hub_features_pure.py`، فرانت: `routes/creator/[username]/*`، `routes/collections/+page.ts|svelte`، `routes/collections/[slug]/*`، `routes/rss.xml/+server.ts`.
- دست‌خورده: `app/api/downloads.py` (فیلترها + سورت‌ها + similar + contributor لینک)، `app/main.py` (دو روتر)، `app/models/models.py` و `app/models/__init__.py`، `DirectoryView.svelte`، `downloads/+page.ts|svelte`، `ListingPage.svelte`، `[slug]/[kind]/[id]/+page.ts`، `SiteFooter.svelte`، `app.html`.

## تست

- `python tests/test_r110_hub_features_pure.py` → ۹ تست سبز (پارس حجم/سال/امتیاز، رتبه‌بندی مشابهت، RSS معتبر و escape، اعتبارسنجی مجموعه، سیم‌کشی بک‌اند و فرانت).
- `pytest` روی این ماشین نصب نیست، پس تست‌ها مستقیم اجرا شدند؛ `svelte-check` هم چون `node_modules` نبود اجرا نشد. `py_compile` روی همهٔ فایل‌های پایتون دست‌خورده پاس شد.
- دو تست قدیمیِ از قبل خراب (نه از این تغییرات): `test_r108_github_projects_pure` که `down_revision` قدیمی `0076_github_projects` را انتظار دارد و `test_steam_crawler_companies_pure` که `sys.path` را ست نمی‌کند.

## پیش از دیپلوی

- `alembic upgrade head` برای `0080_collections`.
