# تغییرات نسخه ۱۰۸ (پیش نویس، بسته هنوز ساخته نشده)

## A) پروژه های گیت هاب برای کاربران
- جدول تازه `github_projects` (مهاجرت `0076_github_projects`) با فیلدهای owner login، repo name، url، description، stars، language، last_release_tag، last_release_url، topics، submitted_by، status (pending/approved/rejected)، admin_note، reviewed_by_id، reviewed_at و created_at. کلید یکتای `full_name_key` (شکل کوچک owner/repo) نمی گذارد یک ریپو دو بار ثبت شود.
- سرویس خالص `app/services/github_projects.py`: خواندن آدرس github.com/owner/repo (با یا بی https، با یا بی .git، با یا بی اسلش آخر)، گرفتن اطلاعات عمومی ریپو از GitHub API بدون توکن (توکن اختیاری فقط سقف ساعتی را بالا می برد)، آخرین نسخه از Releases، و اگر API در دسترس یا rate limit شده بود برگشت به بررسی های پایه و توضیح خود کاربر. پاسخ 404 یعنی «این ریپو در گیت هاب پیدا نشد».
- مسیرهای تازه در `app/api/github_projects.py`: `POST /api/github-projects` (فقط کاربر وارد شده، محدودیت ۱۰ ارسال در ساعت)، `GET /api/github-projects` (فهرست تأییدشده ها برای کارت ها)، و مسیرهای پنل `GET /api/admin/github-projects`، `POST /api/admin/github-projects/{id}/approve` و `POST /api/admin/github-projects/{id}/reject` با همان دسترسی «بررسی و تأیید مطلب» (`moderate_listings`). رد کردن یادداشت فارسی لازم دارد. ریپوی ردشده را می شود دوباره فرستاد و به صف برمی گردد.
- هیچ فایلی از ریپو روی سرور ذخیره نمی شود؛ کارت به خود ریپو و صفحه Releases لینک می دهد.
- فرانت اند: صفحه تازه `/github` با کارت های مربعی هم سبک سایت (نام، توضیح، ستارگان، زبان، موضوع ها، آخرین نسخه و لینک ریپو/Releases) و فرم ارسال ریپو برای کاربر وارد شده؛ صفحه پنل `/admin/github-projects` با تب های وضعیت، جست وجو، تأیید و رد؛ آیتم «پروژه های گیت هاب» در منوی پنل، شمارنده `github_projects_pending` در `/api/admin/overview` و لینک آن در فوتر سایت.

## B) بررسی امنیتی خودکار فایل های ارسالی کاربران
- سرویس تازه `app/services/upload_scan.py`:
  - لیست سفید نوع فایل با بررسی بایت های جادویی: zip، rar، 7z و exe. ناسازگاری پسوند و محتوا، پسوند ناشناخته یا فایل خالی مشکوک است.
  - سقف حجم (پیش فرض ۵۱۲ مگابایت) هم موقع نوشتن فایل و هم در اسکن اعمال می شود.
  - هش sha256 به صورت تکه تکه (بدون خواندن کل فایل در حافظه).
  - بازرسی آرشیو zip بدون استخراج حتی یک بایت: سقف تعداد ورودی، مسیر ناامن (..، مسیر مطلق، حرف درایو، بک اسلش)، فایل اجرایی داخل آرشیو (exe/msi/com/dll/scr)، بمب فشرده سازی (نسبت بزرگتر از ۱۰۰ و حجم بازشده بیش از یک مگابایت یا کل بیش از ۲ گیگابایت)، پسوندهای مسدود داخل آرشیو (bat، cmd، vbs، js، scr، pif، lnk) و پسوند دوگانه مثل photo.jpg.exe. rar و 7z فقط بررسی امضای فایل و آنتی ویروس می شوند چون کتابخانه استاندارد توان فهرست کردنشان را ندارد.
  - ClamAV در صورت وجود `clamscan` روی سرور؛ خط FOUND نتیجۀ آلوده می دهد.
  - VirusTotal در صورت ست بودن `VIRUSTOTAL_API_KEY`؛ هش فایل جست وجو می شود و گزارش مثبت آلوده (یا مشکوک) محسوب می شود.
  - نتیجه یکی از clean / suspicious / infected همراه با دلایل و گزارش کامل است.
- جدول تازه `submission_uploads` (مهاجرت `0077_submission_uploads`) نتیجه اسکن، هش، حجم، نام اصلی و نام قرنطینه، دلایل، گزارش و مسیر انتشار را نگه می دارد.
- مسیر `POST /api/uploads` (کاربر وارد شده، محدودیت ۶ آپلود در ساعت): فایل را تکه تکه با سقف حجم در پوشه قرنطینه می نویسد، اسکن می کند، نتیجه را ذخیره می کند و فقط اگر clean باشد شناسه آپلود را برمی گرداند. فایل مشکوک یا آلوده با پیام فارسی ساده رد می شود و در قرنطینه می ماند.
- پوشه قرنطینه پیش فرض `FRONTEND_DIR/quarantine` است، بیرون از مسیر عمومی `/data`؛ ماونت `/data` هم مسیر `quarantine` را ۴۰۴ می دهد.
- اتصال به جریان ارسال و تأیید: `POST /api/submissions` فیلد اختیاری `upload_id` می گیرد و لینک دانلود فقط وقتی می تواند خالی باشد که فایل سالم پیوست شده باشد. هر آپلود فقط به یک ارسال وصل می شود. در تأیید ارسال، اگر فایلی پیوست باشد همه باید verdict=clean داشته باشند؛ فقط در این صورت `release_clean_upload` فایل را از قرنطینه به `FRONTEND_DIR/data/downloads` کپی می کند و یک پارت `/data/downloads/<sha>-<name>` به مطلب اضافه می کند. فایل مشکوک یا آلوده هرگز به پوشه دانلودها یا سرور دانلود راه پیدا نمی کند.
- فرانت اند: فرم `/submit` امکان انتخاب فایل zip/rar/7z/exe را دارد؛ اول فایل به `/api/uploads` می رود، بعد ارسال ثبت می شود و متن دکمه در مرحله اسکن عوض می شود. صفحه `/admin/submissions` نام فایل، حجم، هش، نتیجه اسکن و دلایل را نشان می دهد و فهرست ارسال های کاربر هم فایل پیوست و وضعیتش را نشان می دهد.
- تنظیمات تازه در `.env.example` و `app/core/config.py`: `UPLOAD_QUARANTINE_DIR`، `UPLOAD_MAX_BYTES`، `VIRUSTOTAL_API_KEY` و `GITHUB_API_TOKEN`.

## تست ها
- `tests/test_r108_upload_scan_pure.py`: ساخت آرشیو zip ساختگی در حافظه و بررسی پاک، پسوند مسدود، path traversal، فایل اجرایی داخل آرشیو، پسوند دوگانه، بمب فشرده سازی، ناسازگاری امضا، فایل خالی و بزرگ، exe و rar و 7z؛ تست پارسر ClamAV و VirusTotal تزریقی؛ تست آزاد نشدن فایل ناسالم و کپی شدن فقط فایل سالم.
- `tests/test_r108_github_projects_pure.py`: خواندن آدرس ریپو (معتبر و نامعتبر)، خواندن پاسخ API، صفحه Releases، خطای ۴۰۴، و بررسی سیم کشی مدل، مهاجرت ها، مسیرها و صفحه های فرانت اند؛ بررسی صفر بودن نیم فاصله در همین فایل تغییرات.

## نکته استقرار
- دو مهاجرت `0076_github_projects` و `0077_submission_uploads` باید مثل همیشه پیش از بالا آمدن نسخه ۱۰۸ اجرا شوند. بسته zip در این مرحله ساخته نمی شود.

## D) گالری استیم و نقشه Par30Games به Steam
- سرویس تازه `app/services/gallery_media.py`: از lookup استیم گالری می سازد. تریلرها فقط لینک خارجی mp4/webm هستند و دانلود نمی شوند. هر تصویر جهت square/portrait/landscape از اندازه شناخته شده آدرس یا اندازه واقعی می گیرد و نسبت افراطی تر از ۳:۱ کنار گذاشته می شود. پوستر، هدر و لوگو وقتی ذخیره سازی از راه دور روشن است (DOWNLOAD_STORAGE_MODE=remote و DOWNLOAD_BASE_URL) با Pillow به WebP کیفیت ۸۰ با حفظ شفافیت تبدیل و روی سرور دانلود در Images/steam/<appid>/<kind>.webp آپلود می شوند؛ DOWNLOAD_UPLOAD_URL و DOWNLOAD_UPLOAD_TOKEN هم پشتیبانی می شوند. اسکرین شات ها لینک خارجی می مانند و خطای شبکه یا Pillow بی سر و صدا به لینک استیم برمی گردد.
- ستون تازه `gallery_media` روی DownloadListing (مهاجرت `0078_listing_gallery_media`، down_revision `0077_submission_uploads`، با inspect تا روی دیتابیس موجود هم امن اجرا شود). `normalize_gallery_media` در `app/services/downloads.py` ردیف خراب را دور می اندازد نه کل ذخیره را، مسیرهای /data و /assets را قبول می کند، تکراری ها را حذف می کند، سقف ۱۲ ردیف دارد و نوع و جهت و اندازه را قطعی می کند. فیلد gallery_media در پاسخ عمومی و fallback ویرایش پنل هم هست.
- سیم کشی گالری: `app/api/steam_crawler.py` در `_create_draft_from_steam` و `app/api/link_import.py` در `_steam_gallery` / `_steam_images` / `_steam_art_for_title` / `_create_gameq_listing` بدنه خام پیش نویس را با gallery_media می فرستند. شاخه build_cover هنوز کاور مربعی می سازد و شاخه سریع هیچ دانلود تصویری ندارد. `read_link` برای لینک استیم حالا trailers را هم برمی گرداند.
- سرویس تازه `app/services/par30_steam_map.py`: خواندن `data/par30_steam_map.json` (مسیر با PAR30_STEAM_MAP_PATH)، کش با mtime و حجم، `appid_for(url=, title=)` اول با آدرس پست (بدون پروتکل، www، query و اسلش آخر) بعد با عنوان یکسان سازی شده، `status()` برای پنل و خطا ندادن در فایل غایب یا خراب. اسکریپت `scripts/match_par30_steam.py` از قبل همین فرم خروجی را می نویسد.
- سیم کشی نقشه: `_steam_art_for_title` در `app/api/link_import.py` اول نقشه را نگاه می کند و بعد `steam_import.match_title` را. در `_worker` کراولر استیم اگر پست پیداشده در نقشه App ID دیگری داشته باشد App ID موثر عوض می شود و lookup دوباره پیش از چک تکراری بودن و ساخت پیش نویس گرفته می شود.
- دو مسیر تازه پنل: `GET /api/admin/steam-crawler/par30-map` (وضعیت و نمونه نقشه) و `POST /api/admin/steam-crawler/par30-map/refresh` که `scripts/match_par30_steam.py` را با subprocess در ترد پس زمینه اجرا می کند (ورودی اختیاری limit، pages، threshold، delay؛ فقط یک اجرای همزمان؛ audit). راهنمای کوتاه: `docs/PAR30_STEAM_MAP_FA.md`.
- تست تازه `tests/test_r108_par30_steam_gallery_pure.py`: نقشه (آدرس، عنوان، اولویت، کش، فایل غایب و خراب)، جهت و اندازه و رد نوار افراطی، WebP با شفافیت، ساخت گالری با لینک خارجی و با ذخیره روی سرور دانلود با fetch و uploader جعلی، برگشت به لینک استیم در خطا، پاکسازی gallery_media با آدرس خراب و بررسی سیم کشی کراولر و ایمپورت و مسیرهای پنل.
- نکته استقرار: کنار مهاجرت های قبلی، `0078_listing_gallery_media` هم پیش از بالا آمدن نسخه ۱۰۸ اجرا شود. اگر سرور دانلود آپلود را قبول نمی کند، گالری خودکار به لینک استیم برمی گردد و چیزی نمی شکند.
