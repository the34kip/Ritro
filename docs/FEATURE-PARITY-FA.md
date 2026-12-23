# آدیت برابری قابلیت های ریترو با استیم، آدیت امنیتی و نقشه راه R1 تا R10

- تاریخ: ۲۳ دسامبر ۲۰۲۶، ۱۴:۴۰ تهران؛ به روزرسانی ۲۳:۲۵ با تصمیم های جدید مالک (۲۳:۲۰ تا ۲۳:۲۲)
- ریپو و مبنا: the34kip/Ritro شاخه main؛ آخرین commit آدیت اولیه e783db1 و کامیت های بعدی f08a280 و b999977
- محدوده: سایت (Ritrohub/ritrohub/RitroHUB.ir/frontend)، بک اند (Ritrohub/ritrohub/Ritro_backend/R.i.s.h)، لانچر (Launcher)، داکیومنت ها و commit ها
- روش: آدیت کامل بدون بازنویسی گسترده؛ فایل های job های در حال اجرا (لانچر LAN/آفلاین، بازطراحی R1، پست های تلگرام، ربات و کراولر) دست نخورده است.
- نام گذاری: واحد پول داخل بازی RP (Ritro Point) است؛ در همه متن ها و رابط کاربری RP نوشته شود، نه RC.
- وضعیت ها: پیاده شده، ناقص، خراب، غایب، برنامه ریزی شده، نامناسب.

## ۰. تصمیم های جدید مالک (۲۳:۲۰ تا ۲۳:۲۲) و کارهای برنامه ریزی شده

### ۰.۱ سرور دانلود آماده است؛ هنر اصلی از سرور دانلود، اسکرین شات و ویدیو مستقیم از استیم

- تصمیم: اکنون سرور دانلود آماده است. تصاویر اصلی هر بازی (cover، hero، logo، capsule، header) روی سرور دانلود ذخیره می شوند و بعدا از همان سرور سرو می شوند. اسکرین شات ها و ویدیوهای بازی مستقیم از لینک استیم می آیند و ذخیره نمی شوند.
- وضعیت فعلی کد: در frontend از ۱۷:۵۸ خرداد؟ نه، در به روزرسانی ۱۷:۵۸ امروز، steamArt.ts و ۶۱ لیستینگ به CDN مستقیم استیم وصل شده اند؛ بک اند upload/remote دارد (`download_upload_url` و `download_upload_token` در config.py، مسیر `Images/steam/<appid>/...`) و download_gate حالت remote دارد. لانچر کش هنری محلی دارد.
- کار برنامه ریزی شده (R2 و R3):
  1. یک خط لوله یکسان برای همه بازی ها: دانلود یکباره cover/hero/logo/capsule/header از استیم، تبدیل به WebP در اندازه های هدف، آپلود روی سرور دانلود با SHA-256 و ثبت URL در DB (جدول جدید media_assets یا ستون dedicated)؛
  2. سرو تصاویر اصلی از URL سرور دانلود با هدر cache طولانی و پشتیبان لینک استیم؛ screenshots و videos فقط لینک مستقیم استیم و هرگز کپی نمی شوند؛
  3. به روزرسانی steamArt.ts/کارت ها برای خواندن آدرس سرور دانلود؛ کش آفلاین لانچر با همین آدرس ها؛
  4. تست بار و پایش سرور دانلود (حجم، پهنای باند)، بدون نگه داشتن تصاویر روی سرور اصلی.
- معیار پذیرش: همه کارت ها و صفحات بازی تصویر اصلی را از سرور دانلود می گیرند؛ هیچ فایل گالری/ویدیو روی سرور نیست؛ اگر سرور دانلود جواب نداد، fallback استیم کار کند.

### ۰.۲ حساب و پروفایل داخلی ریترو: GitHub اصل، Steam به همان حساب لینک

- تصمیم: پروفایل و حساب کاملا داخلی ریترو است؛ حساب با ورود GitHub و Steam ساخته می شود و حساب Steam به همان حساب مبتنی بر GitHub لینک می شود.
- وضعیت فعلی کد: ورود GitHub و Steam جدا هستند؛ account.py اتصال/قطع steam را دارد (steam_unlink) و steam.py `link-start` و callback برای لینک کردن دارد؛ ولی ادغام حساب تکراری GitHub و Steam-only (حساب قبلی با Steam) و یکسان سازی کامل پروفایل یکجا ندارد. users.steam_id یکتاست و github_id یکتاست.
- کار برنامه ریزی شده (R4):
  1. GitHub هویت اصلی؛ بعد از ورود GitHub، دکمه اتصال Steam در حساب؛ اگر Steam از قبل به حساب دیگری وصل است، مسیر تایید مالکیت با کد یکبارمصرف یا تایید ورود به هر دو حساب و سپس merge کنترل شده (انتقال steam_id، دستاوردها، کتابخانه، XP، کامنت ها و...)؛
  2. هیچ ادغام خودکار بدون تایید دو طرف؛ ثبت audit کامل؛ عدم امکان تصاحب حساب دیگری؛
  3. حذف حساب های تکراری در UI با توضیح شفاف؛ نمایش هر دو اتصال (GitHub و Steam) در پروفایل؛
  4. تست های امنیتی ادغام (IDOR، تصاحب، تکرار).
- معیار پذیرش: یک حساب واحد با GitHub به عنوان هویت اصلی و Steam لینک شده؛ پروفایل و کتابخانه و دستاوردها یکسان؛ تلاش برای لینک Steam متعلق به دیگری رد شود.

### ۰.۳ Virtual LAN باید سرتاسر کار کند

- تصمیم: Virtual LAN (شبکه مجازی لانچر) باید واقعا و سرتاسر کار کند.
- وضعیت فعلی: لانچر v1.0.24 (۱۴:۳۳) ZeroTier virtual LAN و Goldberg LAN و Offline Mode را اضافه کرده؛ تست نشده روی ویندوز و LAN واقعی. دستور قبلی بریف استفاده از Bazitory GSE Automation 1.0.2 / LAN بدون Virtual LAN اجباری بود؛ تصمیم جدید مالک الزام کارکرد کامل Virtual LAN را اضافه می کند. هر دو باید هماهنگ شوند: LAN/GSE سنتی به عنوان پایه، Virtual LAN برای بازی های نیازمند شبکه مجازی، بدون بار روی سرور اصلی؛
- کار برنامه ریزی شده (R7): تست دو دستگاهی واقعی (ایجاد شبکه، پیوستن، پینگ، دیدن بازی در LAN، انتقال داده، خروج، بازگشت)، مدیریت خطا و fallback، عدم وابستگی به سرور اصلی (ZeroTier به عنوان لایه اختیاری با راهنمای نصب)، تست با آنتی ویروس/فایروال ویندوز، هماهنگی با job در حال اجرای لانچر.
- معیار پذیرش: دو دستگاه در دو شبکه مختلف بدون تنظیم دستی وارد یک بازی LAN می شوند؛ اگر ZeroTier نصب نباشد، پیام روشن و مسیر مستقیم LAN باقی بماند؛ سرور اصلی بار اضافه نگیرد.

### ۰.۴ کازمتیک ها باید روی حساب و پروفایل دیده شوند

- تصمیم: آیتم های ظاهری خریداری شده باید روی حساب و پروفایل نمایش داده شوند.
- وضعیت فعلی: پروفایل و ظاهر پایه (آواتار، بیو، بنر/رنگ برای Pro) پیاده شده؛ فروشگاه و کازمتیک RP در R1-lite حذف شده و هنوز مالکیت آیتم و رندر در پروفایل وجود ندارد.
- کار برنامه ریزی شده (R8 و R4): جدول inventory(user_id, item_id, acquired_at, source)، آیتم های کازمتیک (قاب آواتار، نشان، رنگ نام، بنر، افکت پروفایل)، رندر در پروفایل عمومی /member و کامنت ها و چت و لانچر، API خرید اتمیک RP، نمایش دارایی ها در صفحه حساب، پیش نمایش در فروشگاه، عدم وابستگی به Charm/Achievement/Level، و تست مالکیت (کاربر دیگر نتواند آیتم یا قاب کسی را عوض کند).
- معیار پذیرش: آیتم خریداری شده بلافاصله در حساب و پروفایل و کنار نام در کامنت/چت دیده شود؛ حذف یا بازپرداخت آن فوری عکس کند.

### ۰.۵ منشن @ کاربران

- تصمیم: منشن (@username) کار کند؛ با منشن یک کاربر، حساب او بازدید شود.
- وضعیت فعلی: هیچ منشن ساختاریافته ای در کامنت ها، انجمن، چت یا لانچر نیست؛ فقط کامنت خصوصی «فقط برای یک نفر» و lookup_user با تطابق دقیق وجود دارد.
- کار برنامه ریزی شده (R5 و R4):
  1. پارسر منشن در متن (فقط نام های کاربری معتبر و فعال، سقف تعداد در هر پیام)، ذخیره لیست mentionها در جدول mentions(source_type, source_id, mentioned_user_id)؛
  2. تبدیل @username به لینک پروفایل (/member/<public_id> یا /creator/<username>) در رندر کامنت و انجمن و چت و smile؛ کلیک روی منشن پروفایل را باز می کند؛
  3. نوتیف برای کاربر منشن شده (اعلان درون برنامه + شمارنده + در لانچر) با رعایت حریم خصوصی؛
  4. جلوگیری از سوء استفاده: سقف منشن، anti-spam، عدم افشای ایمیل یا اطلاعات خصوصی، حذف منشن هنگام حذف پیام؛
  5. هماهنگ با موجودیت public_id و username؛ تغییر نام کاربری منشن های قدیمی را نشکند (ذخیره user_id نه فقط متن).
- معیار پذیرش: نوشتن @username در کامنت باعث لینک شدن و اعلان می شود؛ کلیک روی آن صفحه همان کاربر را باز می کند؛ منشن ناموجود یا غیرفعال لینک نمی شود.

### ۰.۶ اولویت کارهای جدید

- P0: لینک حساب GitHub و Steam با merge امن (R4)، نمایش کازمتیک روی پروفایل پس از R8، منشن و لینک پروفایل (R5).
- P1: انتقال هنر اصلی به سرور دانلود و تست fallback (R2/R3)، Virtual LAN سرتاسر (R7).
- P2: بقیه موارد نقشه راه.

## ۱. خلاصه اجرایی

سایت امروز فروشگاه و فهرست دانلود فارسی است با صفحه اصلی فروشگاه گونه، جستجو و فیلتر پیشرفته، صفحه آیتم با نسخه ها/DLC/تغییرات، امتیاز و کامنت، کتابخانه شخصی، مجموعه ها، پروفایل عمومی، ورود GitHub/Steam/Google/تلفن/رمز، توکن لانچر، آپلود با قرنطینه و اسکن، پنل مدیریت با ماتریس قابلیت، و API دوستان/چت/ویس برای لانچر.

شکاف های اصلی: اورلی، ورکشاپ استیم گونه، مدیر دانلود سایت، اعلان مرکزی، کنترلر، کلاد سیو، 2FA و حذف حساب/خروج داده غایب اند. اقتصاد RP در R1-lite حذف شده (migration 0047) و باید از صفر و اتمیک در R8 ساخته شود. چند قابلیت تکراری/مرده وجود دارد: انجمن (API هست، مسیرها ریدایرکت شده)، wishlist محلی لانچر در برابر کتابخانه سایت، ایمپورت های موازی استیم، CSSهای قدیمی glass-dusk در کنار ritro-design-system-r1.css.

ریسک های امنیتی باز: اسکن AV در سرویس fail-open بود (در endpoint آپلود fail-closed شد)، exe در اسکنر هنوز مجاز است، `/api/account/level` داده کلاینت را می پذیرد، API social لانچر عضویت پارتی و امنیت WS را ندارد.

## ۲. آخرین commit ها و کارهای در حال اجرا

- e783db1: بسته v1.0.24 لانچر؛ b2b9144: tgpost_hide برای مخفی کردن پست های تلگرام؛ 9dbcc55: overlay سورس سایت r113؛ ff54f6d: apply_paid؛ 54857dc: نصب کننده v1.0.23؛ f4bdb37: ritro-design-system-r1.css و تک ایمپورت CSS؛ f8d5dc1/16be6ec/f5a9dee: اسناد هماهنگی و UI-TEXT و PAGES-REVIEW؛ 4fc129e/a2db518: تم لانچر و v1.0.23؛ f08a280: FEATURE-PARITY-FA؛ b999977: uploads fail-closed + favicon + coordination.
- job های در حال اجرا که فایل هایشان باید دست نخورد: job_01mah5s6mf7ve6pt4msxyzzpmb (لانچر LAN/آفلاین)، job_01mah2ehkk6qk8fwmxj20gdqrk (بازطراحی R1)، job_01mah5wmb844xhrr1wjseq307n (پست های تلگرام)، job_01maj46gt2d1spygf64g3tkqga (ربات تلگرام)، job_01maj744qqf9qm4sbm2rmn01ha (ورودی های کراولر سایت).

## ۳. ماتریس قابلیت ها (بخش های A تا O)

راهنما: هر ستون برای همان محصول است. ستون وابستگی مسیرها/جدول ها/APIهای اصلی را کوتاه می آورد.

### A. فروشگاه (Store)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| صفحه اصلی و کشف (هیرو، کاروسل، قفسه ها، چارت، دسته ها، ژانرها) | پیاده شده | پیاده شده | routes/+page.svelte، Store*.svelte، services/feed.py؛ لانچر store.rs/steamui.rs | GET /api/feed؛ app_settings | تکرار داده؛ تمیزکاری R1؛ متوسط/کم |
| جستجو و فیلتر (q، نوع، منبع، شرکت، برچسب، پلتفرم، سال، امتیاز، حجم، مرتب سازی) | پیاده شده | ناقص | routes/downloads، DirectoryView، api/downloads.py list_downloads | GET /api/downloads؛ DownloadListing/ListingEdition | فیلتر سنگین در پایتون؛ متوسط/متوسط |
| صفحه بازی (هیرو، مدیا، نسخه ها، DLC، نیازمندی، تغییرات، مشابه، کامنت، دانلود) | پیاده شده | ناقص | routes/[slug]/[kind]/[id]، ListingPage، SteamHero/SteamList؛ steamui.rs | /api/downloads/{slug}، /listings/{id}، /editions، /patches، /comments، /similar | سنگین؛ R2؛ متوسط/متوسط |
| هنر اصلی از سرور دانلود، اسکرین شات/ویدیو مستقیم استیم | ناقص (تصمیم جدید) | ناقص | steamArt.ts، frontend routes/+page، download_upload_url در config؛ سرویس استیم | آپلود به سرور دانلود؛ DB asset | طبق بخش ۰.۱؛ P1؛ متوسط |
| قیمت و خرید | ناقص | غایب | price_toman/buy_url در _paid_fields | ستون price_toman؛ لینک منبع | فقط برچسب قیمت و دکمه منبع؛ سبد خرید/پرداخت درون سایت نامناسب؛ کم/کم |
| تخفیف و پیشنهاد ویژه | ناقص | غایب | dealsRow از top_picks/paid | app_settings | موتور تخفیف واقعی نیست؛ کم/متوسط |
| علاقه مندی (Wishlist) | پیاده شده | ناقص و تکراری | ListingFavourite؛ wishlist محلی store.rs | POST /downloads/{slug}/library؛ listing_favourites | سینک ندارد؛ متوسط/کم |
| امتیاز و نقد | ناقص | ناقص | RatingIn، ratings، comments | listing_ratings؛ download_comments؛ POST /rate، /comments | نقد بلند/helpful vote غایب؛ متوسط/متوسط |
| صفحه سازنده/ناشر و دنبال کردن | ناقص | غایب | companies.py، routes/creator | companies، users | follow غایب؛ کم/متوسط |
| تازه ها/پرفروش/پیش رو | ناقص | غایب | feed.py sort؛ StoreTopChart | steam_rank، download_count | upcoming غایب؛ کم/کم |
| باندل/DLC | ناقص | غایب | ListingEdition، dlc_count | listing_editions | bundle غایب؛ کم/متوسط |
| برچسب/ژانر/دسته | پیاده شده | ناقص | tags.py، routes/tags | tags | خوب؛ کم/کم |
| سئو، کارت اشتراک، RSS | پیاده شده | نامناسب | Seo.svelte، seo.ts، sitemap.xml، sharecards | /sitemap.xml، /share/{id}.png | بخش ۶؛ کم |
| کنسول/Deck | غایب | نامناسب | - | - | کم |

### B. کتابخانه (Library)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| کتابخانه حساب (ذخیره شده ها/محبوب ها) | پیاده شده | پیاده شده | account.py library، routes/account/library؛ library.rs | GET /account/library؛ listing_favourites | کتابخانه سایت و لانچر سینک نیست؛ متوسط/متوسط |
| کتابخانه نصب شده (اسکن، اجرا، تنظیمات بازی) | نامناسب | پیاده شده | detect.rs، install.rs، gamecfg.rs | محلی/API | قوی؛ تست ویندوز لازم؛ متوسط/کم |
| فیلتر/جستجو کتابخانه | پیاده شده | ناقص | DirectoryView؛ کتابخانه لانچر | /account/library | کم/کم |
| وضعیت نصب/به روزرسانی/حجم | غایب | ناقص | download.rs، install.rs | local | به روزرسانی خودکار بازی غایب؛ متوسط/متوسط |
| مدت بازی/آخرین اجرا | غایب | غایب | - | جدول play_sessions | کم/کم |
| دستاوردها | پیاده شده | پیاده شده | achievements.py، services/achievements.py، user_achievements؛ achievements.rs | /account/achievements و /sync | داده کلاینت قابل جعل؛ متوسط/متوسط |
| مجموعه ها | پیاده شده | غایب | collections.py، routes/collections | collections | کم/کم |
| اشتراک خانگی/خانواده | غایب | نامناسب | - | - | کم |
| بکاپ و آرشیو استیم | نامناسب | ناقص | steam.rs، library.rs | local | نیمه کاره؛ متوسط/متوسط |

### C. دانلودها (Downloads)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| دانلود مستقیم/چندپارتی (خارجی و میزبان) | پیاده شده | پیاده شده | download_gate.py، downloads.py، ListingEdition | POST /downloads/{slug}/request؛ GET /download/{token} | خوب؛ کم |
| سرور دانلود جدا (آماده) | ناقص | پیاده شده | download_gate remote mode، DOWNLOAD_BASE_URL، download_upload_url | infra | آماده شده ولی تست/پایش و migration هنر لازم دارد؛ P1/متوسط |
| مدیر دانلود (صف، توقف، ادامه، .part) | غایب | پیاده شده | download.rs | local | سایت ندارد؛ کم/متوسط |
| سرعت/زمان باقی مانده/حجم | غایب | پیاده شده | download.rs | local | کم |
| اخبار تغییرات/نسخه ها | پیاده شده | ناقص | ListingPatch، routes/updates | /downloads/{slug}/updates | لانچر نمایش دارد نه آپدیت فایل؛ متوسط/متوسط |
| بررسی سلامت فایل (Verify) | غایب | غایب | - | hash در DB | کم/متوسط |
| محدودیت سرعت/زمانبندی | غایب | غایب | - | - | کم |
| گیت حساب/ضد لینک دزدی | پیاده شده | پیاده شده | توکن HMAC و require_scope | SECRET_KEY/DOWNLOAD_SIGNING_KEY | خوب؛ کم |

### D. جامعه (Community)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| انجمن و موضوع ها | ناقص/مرده | غایب | api/community.py؛ hooks.server.ts ریدایرکت /community | community_* | فعال یا حذف؟ متوسط/کم |
| کامنت و پاسخ و ستاره کامنت | پیاده شده | ناقص | downloads.py comments، CommentStar، comment_guard | download_comments، comment_stars | خوب؛ کم |
| منشن @ و لینک حساب | غایب (تصمیم جدید) | غایب | - | جدول mentions و API نوتیف | طبق بخش ۰.۵؛ R5؛ متوسط |
| نقد کامل | غایب | غایب | - | reviews | متوسط/متوسط |
| راهنما و وبلاگ | پیاده شده | غایب | guides.ts/weblog.ts، routes/guides | ثابت | کم |
| گالری اسکرین شات/ویدیو | ناقص | غایب | gallery_media، video.py | ListingGalleryMedia | ویدیو فقط لینک آپارات/یوتیوب؛ کم/متوسط |
| اخبار/پچ نوت | پیاده شده | ناقص | ListingPatch | listing_patches | کم |
| گزارش/بازخورد/تیکت | پیاده شده | غایب | reports.py، feedback.py، support.py | reports/feedbacks/support_tickets | خوب؛ کم |
| مدیریت و بازبینی | پیاده شده | غایب | admin.py، capability matrix | audit_logs | خوب؛ کم |
| ورکشاپ و مود جامعه | ناقص | غایب | submissions.py، uploads.py، upload_scan.py | content_submissions، submission_uploads | امنیت آپلود ناقص؛ بالا/زیاد |

### E. دوستان و چت (Friends & Chat)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| دوستان، کد دوستی و درخواست | غایب | پیاده شده | launcher_social.py، social.rs/friends_ui.rs | launcher_friends (create_all) | migration لازم؛ متوسط/کم |
| وضعیت/playing | غایب | پیاده شده | launcher_presence | /launcher/social/state | لیست playing عمومی است؛ متوسط/کم |
| چت یک به یک | غایب | پیاده شده | launcher_chat، social.rs | فقط دوستان | گروهی و rate limit غایب؛ متوسط/متوسط |
| دعوت/پارتی | غایب | پیاده شده | launcher_invites، launcher_parties | /invites، /party/join | join بدون دعوت آزاد؛ بالا/کم |
| ویس چت | غایب | ناقص | voice.rs (ADPCM 16k)، websocket | /launcher/voice/{room} | عضویت/توکن query/بار سرور؛ متوسط/متوسط |
| منشن در چت/اعلان | غایب (تصمیم جدید) | غایب | - | R5 | بخش ۰.۵؛ متوسط/متوسط |
| بلاک/گزارش/حذف دوست | غایب | ناقص | friend_remove | - | بلاک/گزارش غایب؛ متوسط/کم |
| افراد اخیر/جستجو | غایب | غایب | - | - | کم |

### F. پروفایل ها (Profiles)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| حساب داخلی ریترو (GitHub اصل، Steam لینک) | ناقص (تصمیم جدید) | ناقص | auth.py، github.py، steam.py، account.py link | users.github_id/steam_id؛ جدول merge_requests | بخش ۰.۲؛ P0 R4؛ زیاد |
| صفحه عمومی /member و /creator | پیاده شده | ناقص | routes/member، creator، public_member | /api/members/{public_id} | خوب؛ کم |
| آواتار/بیو/بنر/رنگ | پیاده شده | ناقص | account.py appearance، profiles.py | /account/appearance | خوب؛ کم |
| نشان Pro/ستاره نقش | پیاده شده | پیاده شده | pro.py، ProBadge، RoleStar | users.is_pro | فقط owner؛ خوب |
| کازمتیک روی پروفایل | غایب (تصمیم جدید) | غایب | - | inventory، cosmetics | طبق بخش ۰.۴؛ R8/R4؛ متوسط |
| نمایش دستاورد/کتابخانه/علاقه مندی/لول | پیاده شده | ناقص | public_member، achievements | - | لول قابل جعل؛ متوسط |
| XP و لول | ناقص امنیتی | ناقص | xp.py، levels.py، account.py | users.xp، xp_events | /account/level داده کلاینت؛ بخش ۵ |
| حریم خصوصی نمایش لول | پیاده شده | غایب | show_level | PATCH /account/level | کم |
| آمار استیم | پیاده شده | غایب | steam_stats.py | STEAM_API_KEY | نیاز کلید؛ کم |
| آیتم تزئینی/قاب تجاری | غایب | غایب | - | R8 | وابسته به RP؛ کم |

### G. ورکشاپ (Workshop)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| آپلود مود/فارسی ساز | ناقص | غایب | routes/submit، submissions.py، uploads.py، upload_scan.py | POST /uploads، /submissions | exe/AV؛ بالا/متوسط |
| مرور/جستجوی مود | پیاده شده | پیاده شده | downloads directory | GET /downloads | ورکشاپ مستقل نیست؛ کم |
| نسخه بندی/تاریخچه/وابستگی مود | ناقص | غایب | ListingEdition، patches | editions/patches | نسخه مود و dependency غایب؛ متوسط/متوسط |
| اشتراک/دنبال کردن | ناقص | غایب | ListingFavourite | - | subscribe واقعی غایب؛ کم |
| امتیاز/کامنت/گزارش | پیاده شده | ناقص | comments/ratings/reports | - | کم |
| قرنطینه/بازبینی/تایید انسانی | پیاده شده | غایب | upload_scan.py، admin submissions | submission_uploads.verdict | AV/exe؛ بالا |
| فروش فارسی ساز (قیمت + لینک منبع) | پیاده شده | غایب | price_toman، buy_url | price_toman | فروش درون سایت نیست؛ کم |
| مجموعه ورکشاپ | ناقص | غایب | collections | - | کم |

### H. اورلی (Overlay)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| اورلی درون بازی (FPS، اسکرین شات، چت/دوستان) | غایب | غایب | - | هوک گرافیکی D3D/OpenGL/Vulkan | اولویت پایین، سختی زیاد، ریسک ضد تقلب؛ فعلا نامناسب |

### I. مولتی پلیر (Multiplayer)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| Virtual LAN سرتاسری | نامناسب | ناقص (تصمیم جدید) | Job لانچر؛ ZeroTier v1.0.24؛ gamecfg.rs | local + API سبک | طبق بخش ۰.۳؛ P1 R7؛ متوسط/متوسط |
| LAN/GSE با Bazitory GSE Automation 1.0.2 | نامناسب | ناقص | gamecfg.rs (Goldberg/OnlineFix/RUNE/CODEX) | local | هماهنگ با Virtual LAN؛ متوسط/متوسط |
| دعوت/پارتی/کد اتاق | غایب | پیاده شده | launcher_social.py، social.rs | launcher_parties | عضویت پارتی چک نمی شود؛ بالا/کم |
| صدا (Voice) | غایب | ناقص | voice.rs، websocket | /launcher/voice/{room} | تست نشده؛ متوسط/متوسط |
| Matchmaking/سرور اختصاصی | غایب | غایب | - | - | کم/زیاد |
| Remote Play Together | غایب | غایب | - | - | نامناسب |

### J. تنظیمات (Settings)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| تنظیمات حساب (پروفایل، ظاهر، دستگاه ها، توکن ها، اتصال ها) | پیاده شده | ناقص | routes/account، account.py، sessions.py | /account/* | افزودن اتصال/Switch حساب در R4؛ کم |
| تنظیمات لانچر (مسیر دانلود، زبان، تم، آپدیت) | نامناسب | پیاده شده | main.rs cfg، gamecfg.rs | local | مستندسازی عقب؛ کم |
| زبان/RTL | پیاده شده | پیاده شده | locale fa/en؛ shaping.rs | - | کم |
| تم تیره/روشن | ناقص | ناقص | app.css/glass-dusk/ritro-design-system-r1 | - | محدوده ChatGPT؛ متوسط |
| کنترلر/remap | غایب | غایب | - | - | کم |
| حریم خصوصی | ناقص | غایب | فقط show_level | - | متوسط/متوسط |
| محدودیت پهنای باند/زمانبندی | غایب | غایب | - | - | کم |

### K. اعلان ها (Notifications)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| مرکز اعلان | غایب | غایب | - | notifications | شامل منشن در R5؛ متوسط/متوسط |
| اعلان آپدیت لانچر | نامناسب | پیاده شده | main.rs check_update | local | خوب |
| اعلان دوستی/دعوت/پیام | غایب | ناقص | social_state unread | polling | toast ماندگار ندارد؛ متوسط/متوسط |
| اعلان پاسخ کامنت/منشن | غایب | غایب | - | mentions/notifications | R5؛ متوسط/کم |
| ایمیل امنیتی | پیاده شده | نامناسب | auth.py SMTP | - | کم |
| وب پوش PWA | ناقص | غایب | pwa.ts، sw.js | webpush | کم |
| اعلان تلگرام | پیاده شده | نامناسب | telegram_channel | TelegramOutbox | کانال انتشار؛ کم |

### L. حساب، امنیت و حریم خصوصی (Account/Security/Privacy)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| ورود GitHub/Steam/Google/تلفن/رمز | پیاده شده | پیاده شده | auth.py، github.py، steam.py، google.py، phone_auth.py، auth_guard.py | auth_flows، phone_otps | oauth-first و state یکبارمصرف؛ خوب |
| اتصال Steam به حساب GitHub و merge | ناقص (تصمیم جدید) | ناقص | steam.py link-start/callback، account.py steam_unlink | users.steam_id | بخش ۰.۲؛ P0 R4 |
| نشست ها/دستگاه ها/خروج همه | پیاده شده | پیاده شده | sessions.py، account devices | sessions | خوب |
| توکن API لانچر/اسکوپ | پیاده شده | پیاده شده | api_tokens.py | api_tokens | خوب |
| لاگ امنیتی | پیاده شده | غایب | security-log، audit_logs | audit_logs | خوب |
| 2FA | غایب | غایب | - | - | متوسط/متوسط |
| حذف حساب/خروج داده | غایب | غایب | - | - | متوسط/متوسط |
| نقش ها/ماتریس قابلیت | پیاده شده | غایب | roles.py، admin capability | admin_capabilities | خوب |
| Pro | پیاده شده | ناقص | pro.py، admin owner/users/pro | users.is_pro | فقط owner؛ خوب |

### M. کیف پول، بازار و اقتصاد RP

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| کیف پول RP و تاریخچه | غایب (برنامه ریزی شده) | غایب | حذف در R1-lite (migration 0047) | rp_wallets، rp_ledger | R8؛ زیاد |
| کازمتیک و مالکیت آیتم (نمایش روی پروفایل) | غایب (تصمیم جدید) | غایب | - | inventory | طبق ۰.۴؛ R8/R4؛ متوسط |
| گیفت کارت/شارژ | غایب | غایب | - | gift_cards | هش یکبارمصرف؛ R8 |
| بازار خرید/فروش | غایب | غایب | - | market_items/orders | بدون وابستگی به Charm/Achievement/Level؛ R8 |
| خرید اتمیک/ضد تقلب | غایب | غایب | - | تراکنش و ledger | بخش ۵.۹؛ R8 |
| پنل ادمین RP | غایب | غایب | - | - | فقط owner؛ R8 |

نام گذاری: RP (Ritro Point) در همه متن ها، جدول ها، APIها و UI؛ هیچ جا RC نه.

### N. کنترلر (Controller)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| پشتیبانی/تنظیم کنترلر | غایب | غایب | - | - | بازی ها پشتیبانی دارند؛ اولویت پایین/متوسط |
| remap/پروفایل کنترلر | غایب | غایب | - | - | پایین |

### O. کلاد و همگام سازی بین دستگاه ها

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB | مشکل، اولویت، سختی |
|---|---|---|---|---|---|
| سینک حساب (کتابخانه، علاقه مندی، دستاورد، سطح) | پیاده شده | ناقص | account.py، achievements.py، xp.py | users.xp/achievements/favourites | داده کلاینت؛ متوسط/متوسط |
| سینک سیو بازی (Cloud Saves) | غایب | ناقص | gamecfg.rs «فرستادن سیو به گیت هاب» | API/ریپو اختصاصی | رمزنگاری/نسخه/سهمیه ندارد؛ متوسط/متوسط |
| همگام وضعیت دانلود/نصب | غایب | غایب | - | - | کم |
| همگام تنظیمات | پیاده شده | ناقص | account appearance | - | کم |

## ۴. تکراری ها، نیمه کاره ها و تناقض ها

1. CSS موازی: app.css، glass-dusk*.css، card-hover.css و ritro-design-system-r1.css؛ فقط r1 ایمپورت می شود؛ فایل های قدیمی مرده اند.
2. انجمن سایت: API و جدول و کامپوننت هست ولی hooks.server.ts مسیرها را ریدایرکت می کند؛ فعال یا حذف کامل.
3. wishlist لانچر با کتابخانه سایت یکی نیست.
4. دو مسیر XP: award سرور و /account/level که xp کلاینت را می پذیرد.
5. ایمپورت های موازی: steam_crawler، auto_import، link_import، import_mods، gb_pipeline.
6. تلگرام: پست های کانال bot-only هستند ولی publish_listing و moderate_download هر دو telegram_channel.post_listing را صدا می زنند.
7. لانچر: دو نصب کننده (iss و nsi)، بسته portable، job PySide6 متوقف و Rust egui ادامه؛ README ها هماهنگ نیستند.
8. launcher_social جدول ها را با create_all می سازد نه alembic.
9. FEATURES-100x6-FA با این سند همپوشانی دارد؛ این سند مرجع وضعیت فعلی و نقشه راه است.
10. نام واحد پول: RP مرجع است.
11. مولتی پلیر: دستور قبلی Bazitory GSE/LAN بدون Virtual LAN اجباری بود؛ تصمیم جدید الزام کارکرد کامل Virtual LAN است؛ باید هر دو هماهنگ شوند (LAN پایه + Virtual LAN اختیاری/کارکردی).
12. تصاویر: تا امروز عکس ها مستقیم از CDN استیم می آمدند؛ تصمیم جدید سرور دانلود برای هنر اصلی می خواهد؛ مهاجرت باید یکباره و یکنواخت برای همه بازی ها باشد نه دستی.

## ۵. آدیت امنیتی (اولویت مالک ۱۴:۱۵)

هدف: کاربر عادی نتواند نقش، Pro، موجودی RP یا داده دیگران را تغییر دهد و نتواند بدافزار روی سرور بکارد.

### ۵.۱ کنترل های مثبت تایید شده

- تغییر نقش با capability manage_staff/manage_users؛ owner فقط با GitHub numeric ID؛ Pro فقط owner_user؛ همه audit. pally ops فقط با توکن ops و کاربر admin/owner؛ bot sync با compare_digest؛ توکن ها فقط هش.
- مسیرهای ادمین کوکی محورند و توکن Bearer هرگز مسیر ادمین را باز نمی کند.
- CORS دقیق، رد مبدا نامعتبر در متدهای تغییردهنده، هدرهای امنیتی، docs خاموش در production، اعتبارسنجی تنظیمات production.
- IDOR: پروفایل/نشست/توکن/کالکشن/تیکت/کامنت خصوصی owner check دارند؛ lookup_user تطابق دقیق؛ collections فقط سازنده.
- گیت دانلود: توکن HMAC کوتاه عمر، وابسته به user و listing؛ path traversal در _safe_key/local_file بسته؛ StaticFiles مسیرهای downloads/quarantine را ۴۰۴ می کند.
- آپلود تصویر: Pillow verify، WebP، سقف حجم/پیکسل، نام تصادفی/هش؛ media NAME_RE.
- SSRF: url_guard با IP عمومی و بررسی ریدایرکت.

### ۵.۲ S1 (بالا) اسکن آنتی ویروس fail-open

- مسیر: app/services/upload_scan.py، Dockerfile.
- مشاهده: clamscan در ایمیج نیست و VIRUSTOTAL_API_KEY اختیاری است؛ پس فایل فقط با بررسی ساختاری clean می گرفت.
- اصلاح در endpoint (app/api/uploads.py، commit b999977): fail-closed؛ بدون پاسخ ClamAV یا VirusTotal، verdict به suspicious با دلیل antivirus_unavailable تغییر می کند. env `UPLOAD_REQUIRE_AV=0` خاموش کردن اضطراری. پسوند exe در endpoint رد می شود.
- کار سرور: نصب clamav/clamd و freshclam یا تنظیم VIRUSTOTAL_API_KEY؛ تا آن زمان آپلودها با پیام روشن رد می شوند.

### ۵.۳ S2 (بالا) exe در اسکنر مجاز است

- ALLOWED_EXTENSIONS در app/services/upload_scan.py هنوز exe دارد و تست tests/test_r108_upload_scan_pure.py آن را تایید می کند. برخلاف سیاست «زیپ ساده بدون exe». باید exe از اسکنر حذف و تست به روز شود؛ exe داخل zip همین الان suspicious است.

### ۵.۴ S3 (متوسط) داده پیشرفت از کلاینت

- POST /api/account/level مقدار xp/level/achievements/games را از کلاینت می پذیرد و user.xp = max(stored, data.xp) می ثبت. achievements/sync هم خودگزارشی است. اصلاح: منبع XP فقط xp_events سرور؛ سقف delta روزانه؛ حذف/محدود کردن endpoint; برچسب خودگزارشی در UI.

### ۵.۵ S4 (متوسط) API اجتماعی لانچر

- launcher_social.py: party_join بدون دعوت آزاد؛ party_state و /voice/{room} عضویت پارتی را چک نمی کنند؛ _ws_auth انقضا و is_active را چک نمی کند؛ توکن در query string؛ لیست playing عمومی؛ شمارش با id عددی؛ جدول ها create_all نه alembic؛ rate limit ندارد.
- اصلاح: عضویت اجباری، join دعوت محور، احراز هویت WS با هدر/اولین پیام، بررسی نشست، محدود کردن playing به دوستان، alembic، rate limit.

### ۵.۶ S5 (متوسط) سطح اجرای فایل و دانلود میزبان

- نام فایل ذخیره شده پسوند اصلی را نگه می دارد؛ سرور دانلود remote باید اجرای اسکریپت و دسترسی مستقیم را ببندد؛ راهنماهای storage_gate موجود است. اصلاح: allowlist پسوند در release، Content-Disposition: attachment، nosniff، بررسی سرور remote.

### ۵.۷ S6 (متوسط) گروه های آپلود

- سرگروه گروه تاییدشده می تواند هر حساب فعال را بدون رضایت عضو کند. اصلاح: دعوت/تایید دوطرفه، بررسی capability تایید گروه، audit.

### ۵.۸ S7 (کم) شمارش کلیک

- POST /click و /go برای مهمان شمارش را بالا می برند. اصلاح: شمارش یکتا بر اساس نشست/توکن.

### ۵.۹ الزامات اتمیک اقتصاد RP (R8)

- هیچ endpoint اقتصاد RP الان وجود ندارد (حذف در R1-lite). الزامات: موجودی در rp_wallets فقط با UPDATE شرطی (balance >= price) یا SELECT FOR UPDATE در یک تراکنش؛ دفتر کل double-entry با idempotency key؛ قیمت و مقدار فقط سرور؛ خرید اتمیک (کسر موجودی، مالکیت آیتم، ledger، audit در یک تراکنش و rollback کامل در خطا)؛ گیفت کارت هش یکبارمصرف با انقضا و rate limit؛ پنل ادمین RP فقط owner با audit؛ بدون وابستگی Charm/Achievement/Level؛ تست همزمانی، موجودی منفی، تغییر role/is_pro در بدنه، IDOR.

## ۶. آدیت سئو و سرچ کنسول (درخواست ۱۴:۳۹)

- Seo.svelte: title، description، keywords، canonical، robots، hreflang، og:site_name=Ritrohub، og/twitter، JSON-LD.
- lib/seo.ts: webSiteLd با #website و alternateName Ritrohub؛ organizationLd با #organization و لوگوی 512x512؛ itemListLd در صفحه اصلی.
- صفحه اصلی: عنوان/توضیح/کلمات کلیدی فارسی؛ JSON-LD شامل WebSite + Organization + ItemList.
- app.html: تایید گوگل، favicon های PNG، manifest؛ لینک favicon.ico اضافه شد (b999977).
- sitemap.xml و robots.txt: همه صفحات عمومی و لیستینگ های تاییدشده.
- کار مالک در Search Console (pally دسترسی ندارد): ثبت https://ritrohub.ir/sitemap.xml، URL Inspection و Request indexing برای `/`، تست Rich Results. Site name گوگل از og:site_name و Organization خوانده می شود و بعد از index به روز می شود.

## ۷. نقشه راه مرحله ای R1 تا R10

| مرحله | هدف | خروجی ها | وابستگی | معیار پذیرش | تخمین |
|---|---|---|---|---|---|
| R1 | هویت طراحی و سیستم طراحی | تکمیل DESIGN-SYSTEM و ritro-design-system-r1.css؛ یکدست کردن صفحه ها؛ حذف CSS مرده | محدوده CSS فقط ChatGPT؛ مارک آپ Pally | یک CSS فعال، بدون شکستن کلاس ها، تم تیره/روشن | ۳ تا ۵ روز |
| R2 | فروشگاه و صفحات بازی | صفحه بازی کامل؛ هنر اصلی از سرور دانلود (بخش ۰.۱)، اسکرین شات/ویدیو مستقیم استیم؛ فیلتر سبک؛ حذف بخش های خالی | R1؛ سرور دانلود | تصاویر اصلی از سرور دانلود با fallback استیم؛ بدون ذخیره گالری/ویدیو | ۶ تا ۸ روز |
| R3 | کتابخانه و دانلود | کتابخانه متحد؛ مدیر دانلود سایت؛ verify؛ آرشیو؛ مسیر امن دانلود؛ تست remote server | R2؛ سرور دانلود | دانلود با توکن، ادامه، تست بار و پایش | ۵ تا ۸ روز |
| R4 | حساب و پروفایل | حساب داخلی: GitHub اصل + Steam لینک (بخش ۰.۲)؛ merge امن؛ پروفایل، Pro، دستاورد، لول سرورمحور، حریم خصوصی؛ نمایش کازمتیک (آماده برای R8) | S3؛ بخش ۰.۲ | یک حساب واحد GitHub+Steam؛ تست تصاحب/IDOR؛ لول سرورمحور | ۶ تا ۸ روز |
| R5 | دوستان، چت، اعلان ها و منشن | انتقال social به alembic؛ امنیت پارتی/ویس؛ منشن @ و لینک پروفایل (بخش ۰.۵)؛ مرکز اعلان سایت و لانچر | R4 | تست دو حساب؛ منشن اعلان و لینک می دهد؛ عضویت اجباری؛ بدون توکن در URL | ۷ تا ۹ روز |
| R6 | جامعه و ورکشاپ | تصمیم انجمن؛ ورکشاپ مود؛ نسخه بندی؛ آپلود امن با AV | S1/S2 | آپلود fail-closed، بدون exe، بازبینی | ۸ تا ۱۰ روز |
| R7 | مولتی پلیر و اورلی | Virtual LAN سرتاسر (بخش ۰.۳) + Bazitory GSE/LAN پایه؛ overlay اختیاری سبک | هماهنگی job لانچر | تست دو دستگاه واقعی؛ fallback مستقیم LAN؛ بار پایین سرور | ۱۰ تا ۱۴ روز |
| R8 | اقتصاد RP و کازمتیک | کیف پول RP، دفتر کل، بازار، گیفت کارت، inventory، رندر کازمتیک روی حساب/پروفایل (بخش ۰.۴)، پنل ادمین | R4؛ قواعد ۵.۹ | خرید اتمیک و تست همزمانی؛ آیتم بلافاصله روی پروفایل؛ همه RP | ۱۰ تا ۱۵ روز |
| R9 | امنیت، حریم خصوصی، تنظیمات | اعمال S1 تا S7؛ 2FA؛ حذف حساب/خروج داده؛ تنظیمات؛ rate limit؛ تست نفوذ پایه | R8 | تست IDOR/race؛ CI سبز | ۵ تا ۸ روز |
| R10 | یکپارچگی و تست | E2E سایت/لانچر/API؛ smoke test؛ دیپلوی؛ پایش؛ مستندات | همه | همه مسیرها تست شده؛ مانیتورینگ/بکاپ | ۵ تا ۷ روز |

## ۸. تصمیم های لازم از مالک

1. انجمن سایت: فعال شود یا حذف؟
2. XP/لول: سرورمحور با رخداد لانچر یا حذف /account/level؟
3. آپلود: نصب ClamAV یا تنظیم VirusTotal برای فعال شدن دوباره آپلودها؟
4. Virtual LAN: ZeroTier اختیاری بماند یا اجباری برای بازی های خاص؟ Bazitory GSE هم پایه بماند؟
5. RP: دامنه بازار و درگاه پرداخت داخلی؛ قیمت کازمتیک ها.
6. حساب: در ادغام Steam قدیمی با GitHub، کدام حساب اصلی می ماند؟ (پیشنهاد: حساب GitHub، انتقال دارایی ها و حذف حساب Steam-only پس از تایید).

## ۹. فایل های کلیدی بررسی شده

- سایت: src/routes/*، src/lib/components/*، src/lib/seo.ts، Seo.svelte، app.html، sitemap.xml، robots.txt، hooks.server.ts
- بک اند: app/main.py، app/api/*.py، core/security.py، core/production.py، core/rate_limit.py، services/roles.py، accounts.py، auth_guard.py، sessions.py، api_tokens.py، pro.py، upload_scan.py، download_gate.py، url_guard.py، image_mirror.py، bot_sync.py، launcher_social.py، pally_ops*.py، models/models.py
- لانچر: main.rs، steamui.rs، store.rs، library.rs، download.rs، install.rs، gamecfg.rs، detect.rs، achievements.rs، steam.rs، social.rs، friends_ui.rs، voice.rs، api.rs
- تست ها: ۷۵ فایل تست از جمله test_r108_upload_scan_pure.py و test_xp.py
