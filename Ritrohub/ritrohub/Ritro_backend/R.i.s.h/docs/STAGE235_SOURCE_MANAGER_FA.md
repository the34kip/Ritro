# Stage235 — Source Manager و Unified Distribution

## وضعیت پیاده‌سازی‌شده

- قرارداد Adapter در `app/sources/base.py` تعریف شده است: initialize، authenticate، availability، search، metadata، download resolution، version، compatibility، status و error reporting.
- `SteamAdapter` از Steam Store عمومی برای جست‌وجو و متادیتا استفاده می‌کند. دریافت فایل بازی و ورود حساب کاربر در Ritro پیاده‌سازی نشده و باید از Steam Client رسمی انجام شود. رمز Steam در Ritro دریافت یا ذخیره نمی‌شود.
- `RitroStorageAdapter` ریشه staging را محدود می‌کند، Path Traversal و symlink را رد می‌کند و SHA-256 فایل را بررسی می‌کند. توزیع نسخه‌های منتشرشده همچنان از سرویس Storage فعلی Backend انجام می‌شود.
- `Pnegar` فقط منبع مرجع اطلاعاتی است؛ هیچ فایل یا لینک مستقیم بدون مجوز ثبت نمی‌شود.
- `P30DayCatalogAdapter` فقط تطبیق‌های عمومی تأییدشدهٔ موجود در دیتابیس Stage233 را جست‌وجو و metadata مرجع را برمی‌گرداند. اسکن عمومی P30Day همچنان با feature flag و robots.txt کنترل می‌شود؛ هیچ فایل یا لینک دانلودی از P30Day ارائه نمی‌شود.
- `GameUp` غیرفعال است تا API و اجازهٔ توزیع قابل‌اثبات در دسترس باشد.

## مدل داده و سازگاری

Migration `0038_unified_distribution_core` جدول‌های `catalog_games`، `catalog_sources`، `catalog_source_releases`، `download_jobs` و `activation_records` را اضافه می‌کند و `projects.catalog_game_id` را ایجاد می‌کند.

برای جلوگیری از سیستم موازی، Mod و Localization همچنان Projectهای موجود با category مربوط هستند؛ با `catalog_game_id` به بازی canonical متصل می‌شوند. فایل‌های انتشار همان `releases` موجود باقی می‌مانند و `catalog_source_releases.release_id` در صورت وجود به آن‌ها ارجاع می‌دهد.

## APIهای اصلی

- `GET /api/distribution/sources`: منابع فعال و مجاز برای نمایش عمومی.
- `GET /api/distribution/sources/{source_id}/search`: جست‌وجوی Steam Store یا تطبیق‌های تأییدشدهٔ P30Day؛ بدون direct download.
- `GET /api/distribution/catalog`: کاتالوگ canonical منتشرشده.
- `GET /api/distribution/catalog/{slug}`: جزئیات بازی و پروژه‌های مرتبط.
- `GET /api/distribution/catalog/{slug}/select-release`: انتخاب فقط از بین نسخه‌هایی که authorization، availability، checksum و compatibility آن‌ها صریحاً تأیید شده است.
- `POST /api/distribution/jobs`: ایجاد Job برای Release عمومی و تأییدشده؛ Job به کاربر واردشده تعلق دارد و مجوز فایل کوتاه‌مدت صادر می‌شود.
- `POST /api/distribution/jobs/{id}/claim`: کلاینت بومی پس از احراز هویت Job سایت را claim می‌کند و URL کوتاه‌مدت جدید می‌گیرد. در حالت handoff، مرورگر bearer URL را دریافت نمی‌کند.
- `GET /api/distribution/jobs/{id}/file`: اعتبارسنجی token hash، مالکیت غیرمستقیم از طریق bearer token، expiry و وضعیت Release؛ سپس redirect فقط به route داخلی انتشار.
- `PATCH /api/distribution/jobs/{id}`: همگام‌سازی وضعیت و bytes انتقال‌یافته توسط مالک Job.
- `POST/GET/PATCH /api/distribution/activations`: ثبت و همگام‌سازی وضعیت نصب محلی با مالکیت کاربر. مسیر نصب محلی به سرور ارسال نمی‌شود.
- `/api/admin/distribution/*`: مدیریت منبع، import متادیتای Steam، مدیریت بازی‌ها، اتصال Project به Game، ثبت Source Release و پایش Job؛ فقط Owner.

## Website و Electron handoff

صفحه Project و کارت‌های کاتالوگ ابتدا با نشست وب Job می‌سازند و سپس `ritro://job/?job_id=...` را باز می‌کنند. Electron در main process با نشست ذخیره‌شده خودش Job را claim می‌کند، مسیر ذخیره را از کاربر می‌گیرد و دانلود را با URL مجاز انجام می‌دهد. bearer token به renderer ارسال نمی‌شود. اگر نشست وب و Electron متعلق به دو حساب متفاوت باشد، claim رد می‌شود.

دانلود Electron از SHA-256 و Resume موجود استفاده می‌کند. URL تازهٔ کوتاه‌مدت برای همان release با همان checksum می‌تواند partial قبلی را resume کند؛ partial مربوط به release یا checksum متفاوت پاک می‌شود.

## Activation

نصب Mod موجود همچنان از `modInstaller` استفاده می‌کند: مسیرها را محدود می‌کند، فایل‌های قبلی را backup می‌گیرد، rollback هنگام خطا دارد و هنگام uninstall تغییرات کاربر را حفظ می‌کند. بعد از نصب موفق، Electron یک `activation_record` کمینه به Backend ارسال می‌کند؛ در صورت عدم دسترسی شبکه، نصب محلی حفظ و sync به‌عنوان pending ثبت می‌شود.

## محدودیت‌های فعلی

- اتصال واقعی Steam Client برای تشخیص نصب، نصب/به‌روزرسانی بازی و entitlement هنوز کامل نشده است.
- GameUp direct integration ندارد؛ P30Day فقط catalog-reference است و Pnegar فقط reference metadata است.
- چندبخشی، pause/cancel و صف دانلود یکپارچه هنوز کامل نشده‌اند. لینک پارت‌های قدیمی سایت همچنان مسیر جداگانه دارند.
- Source selection endpoint آماده است، اما انتخاب خودکار آن هنوز به تمام مسیرهای ایجاد Job وصل نشده است.
- Mod profile، فعال/غیرفعال‌سازی مستقل، conflict/load-order و repair کامل هنوز پیاده نشده‌اند.
- پنل Owner مدیریت منابع، import کاتالوگ Steam، اتصال پروژه و مشاهده Jobها را دارد؛ رابط کامل release approval و همه عملیات مدیریتی هنوز باقی است.
- SvelteKit build/check، Docker build و Windows installer در این محیط اجرا نشدند.
