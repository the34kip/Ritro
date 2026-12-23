# آدیت برابری قابلیت های ریترو با استیم، آدیت امنیتی و نقشه راه R1 تا R10

- تاریخ: ۲۳ دسامبر ۲۰۲۶، ۱۴:۴۰ تهران
- ریپو و مبنا: the34kip/Ritro شاخه main، آخرین commit بررسی شده: e783db1 (۱۴:۱۶ تهران، v1.0.24 launcher bundle)
- محدوده بررسی: سایت (Ritrohub/ritrohub/RitroHUB.ir/frontend)، بک اند (Ritrohub/ritrohub/Ritro_backend/R.i.s.h)، لانچر (Launcher)، داکیومنت ها و آخرین commit ها
- روش: آدیت کامل و بدون بازنویسی گسترده. هیچ فایل job های در حال اجرا (لانچر LAN/آفلاین، بازطراحی R1، مخفی کردن پست های تلگرام) تغییر داده نشد.
- قاعده نام گذاری: واحد پول داخل بازی RP (Ritro Point) است. در همه متن ها و رابط کاربری RP نوشته شود، نه RC. در این سند نیز همه جا RP است.
- وضعیت ها: پیاده شده، ناقص، خراب، غایب، برنامه ریزی شده، نامناسب.

## ۱. خلاصه اجرایی

سایت امروز یک فروشگاه و فهرست دانلود فارسی با این بخش هاست: صفحه اصلی فروشگاه گونه، جستجو و فیلتر پیشرفته، صفحه آیتم با نسخه ها و DLC و اخبار تغییرات، امتیاز و کامنت، کتابخانه شخصی، مجموعه های عمومی، پروفایل عمومی عضو، ورود با GitHub/Steam/Google/تلفن/رمز، توکن لانچر، اعلان تغییرات لانچر، آپلود کاربر با قرنطینه و اسکن، پنل مدیریت با ماتریس قابلیت، و APIهای دوستان/چت/ویس برای لانچر.

شکاف های اصلی تا برابری با استیم:

- اورلی، ورکشاپ استیم گونه، مدیر دانلود در سایت، اعلان مرکزی، کنترلر، کلاد سیو، 2FA و حذف حساب/خروج داده غایب اند.
- اقتصاد RP (کیف پول، بازار، گیفت کارت) در R1-lite حذف شده و جدول هایش در migration 0047 پاک شده اند؛ پس فعلا هیچ چیز اقتصادی وجود ندارد و باید تمیز و اتمیک در R8 ساخته شود.
- چند قابلیت تکراری یا مرده: انجمن سایت (API هست ولی صفحه هایش به /downloads و /admin ریدایرکت می شوند)، wishlist محلی لانچر در برابر کتابخانه سایت، چند مسیر موازی ایمپورت استیم، CSSهای قدیمی glass-dusk در کنار ritro-design-system-r1.css.
- چند ریسک امنیتی باز: اسکن آنتی ویروس fail-open است (ClamAV در ایمیج نیست و VirusTotal اختیاری است)، پسوند exe در آپلود مجاز است، endpoint /api/account/level مقدار xp را از کلاینت می پذیرد، و API جدید social لانچر بررسی عضویت پارتی و امنیت WS را ندارد.

## ۲. آخرین commit ها و کارهای در حال اجرا

- e783db1 (۱۴:۱۶) بسته v1.0.24 لانچر (chunk ها و loader و workflow تست لانچر)
- b2b9144 (۱۴:۰۳) ops: tgpost_hide.py برای unpublish کردن پست های فارسی ساز کانال تلگرام (bot-only)
- 9dbcc55 (۱۳:۲۳) overlay آرشیو سورس سایت r113
- ff54f6d (۱۳:۲۳) اصلاح apply_paid روی ListingPage
- 54857dc (۱۳:۲۰) نصب کننده v1.0.23 روی سایت
- f4bdb37 (۱۳:۱۸) افزودن src/ritro-design-system-r1.css و تک ایمپورت CSS در +layout.svelte
- f8d5dc1، 16be6ec، f5a9dee (۱۳:۱۷) اسناد هماهنگی، PAGES-REVIEW-FA و UI-TEXT-FA از ritropeak
- 4fc129e و a2db518 (۱۳:۱۶) patch تم سایت و v1.0.23 لانچر

job های در حال اجرا که فایل هایشان نباید همزمان ویرایش شود:

- job_01mah5s6mf7ve6pt4msxyzzpmb: لانچر، مود Virtual LAN و آفلاین (Launcher/src/*، social/voice، بک اند launcher_social)
- job_01mah2ehkk6qk8fwmxj20gdqrk: بازطراحی R1 سایت (Svelte components/routes)
- job_01mah5wmb844xhrr1wjseq307n: مخفی کردن پست های تلگرام (ops و DB)

## ۳. ماتریس قابلیت ها (بخش های A تا O)

راهنما: وضعیت هر ستون برای همان محصول (سایت یا لانچر) است. ستون فایل/وابستگی مهم ترین مسیرها و جدول ها و APIهای مرتبط را کوتاه می آورد.

### A. فروشگاه (Store)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| صفحه اصلی و کشف (هیرو، کاروسل، قفسه ها، چارت، دسته ها، ژانرها) | پیاده شده | پیاده شده | routes/+page.svelte، components/Store*.svelte، services/feed.py؛ لانچر store.rs/steamui.rs | GET /api/feed؛ app_settings daily_top_picks | تکرار زیاد داده در بخش ها؛ تمیزکاری بعد از R1؛ اولویت متوسط، سختی کم |
| جستجو و فیلتر (q، نوع، منبع، شرکت، برچسب، پلتفرم، سال، امتیاز، حجم، مرتب سازی) | پیاده شده | ناقص | routes/downloads/+page.svelte، DirectoryView.svelte، api/downloads.py list_downloads | GET /api/downloads؛ جدول DownloadListing و ListingEdition | فیلتر پلتفرم/حجم/برچسب در پایتون روی همه ردیف ها اسکن می شود؛ با رشد دیتا کند؛ اولویت متوسط، سختی متوسط |
| صفحه بازی/آیتم (هیرو، مدیا، نسخه ها، DLC، نیازمندی، تغییرات، مشابه، کامنت، دانلود) | پیاده شده | ناقص | routes/[slug]/[kind]/[id]، components/ListingPage.svelte، SteamHero/SteamList؛ لانچر steamui.rs | GET /api/downloads/{slug}، /api/listings/{id}، /editions، /patches، /comments، /similar | صفحه سنگین و پرکامپوننت؛ نسخه موبایل/کارایی؛ اولویت متوسط، سختی متوسط |
| قیمت و خرید | ناقص | غایب | price_toman و buy_url در api/downloads.py _paid_fields | ستون price_toman؛ لینک منبع | فقط برچسب «پولی - N تومان» و دکمه رفتن به منبع؛ سبد خرید و پرداخت درون سایت به دلیل مدل سایت نامناسب است؛ اولویت کم، سختی کم |
| تخفیف و پیشنهاد ویژه | ناقص | غایب | dealsRow در +page.svelte از top_picks و paid | app_settings | موتور تخفیف واقعی وجود ندارد؛ فقط نمایش انتخاب ها؛ اولویت کم، سختی متوسط |
| علاقه مندی (Wishlist) | پیاده شده | ناقص و تکراری | ListingFavourite در account.py؛ لانچر store.rs WishItem محلی | POST /api/downloads/{slug}/library؛ جدول listing_favourites | wishlist لانچر محلی است و با کتابخانه سایت سینک نمی شود؛ اولویت متوسط، سختی کم |
| امتیاز و نقد کاربران | ناقص | ناقص | RatingIn، Rating service، comments در downloads.py | listing_ratings، download_comments؛ POST /rate، /comments | امتیاز ۱ تا ۵ و کامنت هست؛ نقد بلند، helpful vote و پاسخ سازنده غایب؛ اولویت متوسط، سختی متوسط |
| صفحه سازنده/ناشر و دنبال کردن | ناقص | غایب | api/companies.py، routes/creator/[username] | companies، users | صفحه هست، follow و اعلان تازه ها غایب؛ اولویت کم، سختی متوسط |
| تازه ترین ها / پرفروش / پیش رو | ناقص | غایب | feed.py sort=popular/newest؛ StoreTopChart | steam_rank، download_count | upcoming غایب؛ پرفروش ها بر اساس steam_rank و بازدید است؛ اولویت کم، سختی کم |
| باندل / DLC | ناقص | غایب | ListingEdition، dlc_count | listing_editions | DLC به شکل نسخه هست؛ bundle واقعی غایب؛ اولویت کم، سختی متوسط |
| برچسب، ژانر، دسته | پیاده شده | ناقص | tags.py، services/tags.py، routes/tags | tags، listing tags | نرمال سازی فارسی خوب است؛ تگ های معلق تا تایید ادمین؛ اولویت کم، سختی کم |
| سئو، کارت اشتراک، RSS | پیاده شده | نامناسب | Seo.svelte، lib/seo.ts، sitemap.xml، feed.xml، sharecards | GET /share/{id}.png، /sitemap.xml | جزئیات در بخش ۶ |
| کنسول/Deck (سازگاری) | غایب | نامناسب | - | - | اولویت کم |

### B. کتابخانه (Library)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| کتابخانه حساب (ذخیره شده ها و محبوب ها) | پیاده شده | پیاده شده | routes/account/library، account.py library، ListingFavourite؛ لانچر library.rs | GET /api/account/library؛ جدول listing_favourites | کتابخانه سایت و لانچر جدا هستند و سینک نیستند؛ اولویت متوسط، سختی متوسط |
| کتابخانه نصب شده (اسکن دیسک، اجرا، تنظیمات بازی) | نامناسب | پیاده شده | Launcher/src/detect.rs، install.rs، gamecfg.rs | فایل های محلی؛ لانچر API | قابلیت قوی لانچر؛ تست نشده روی ویندوز تازه؛ اولویت متوسط، سختی کم |
| فیلتر، مرتب سازی و جستجوی کتابخانه | پیاده شده | ناقص | DirectoryView، account/library؛ کتابخانه لانچر | GET /api/account/library | اولویت کم، سختی کم |
| وضعیت نصب، به روزرسانی و حجم | غایب | ناقص | download.rs، install.rs | local | به روزرسانی خودکار بازی غایب؛ اولویت متوسط، سختی متوسط |
| مدت بازی و آخرین اجرا | غایب | غایب | - | جدول جدید play_sessions | غایب؛ اولویت کم، سختی کم |
| دستاوردها | پیاده شده | پیاده شده | achievements.py، services/achievements.py، user_achievements؛ لانچر achievements.rs | GET/POST /api/account/achievements و /sync | داده از کلاینت است و قابل جعل؛ نمایش در پروفایل؛ اولویت امنیتی متوسط، سختی متوسط |
| مجموعه ها (Collections) | پیاده شده | غایب | api/collections.py، routes/collections، user_collections | collections، collection_listings | اولویت کم، سختی کم |
| اشتراک خانگی / خانواده | غایب | نامناسب | - | - | اولویت کم |
| بکاپ و آرشیو استیم | نامناسب | ناقص | Launcher/src/steam.rs، library.rs | local | کار نیمه کاره در job متوقف؛ اولویت متوسط، سختی متوسط |

### C. دانلودها (Downloads)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| دریافت مستقیم و چندپارتی (لینک خارجی و میزبان) | پیاده شده | پیاده شده | download_gate.py، downloads.py، ListingEdition | POST /api/downloads/{slug}/request و GET /api/download/{token} | منطق خوب؛ لینک میزبان با توکن کوتاه عمر و وابسته به حساب؛ اولویت کم |
| مدیر دانلود (صف، توقف، ادامه، .part) | غایب | پیاده شده | Launcher/src/download.rs | local | سایت مدیر دانلود ندارد؛ اولویت کم، سختی متوسط |
| سرعت، زمان باقی مانده، حجم کل | غایب | پیاده شده | download.rs، main.rs | local | اولویت کم |
| سرور دانلود جدا و بار سبک | ناقص | پیاده شده | download_gate.py remote mode، DOWNLOAD_BASE_URL | download_base_url | حالت remote هست ولی تست و پایش کامل ندارد؛ اولویت متوسط، سختی متوسط |
| اخبار تغییرات و نسخه ها | پیاده شده | ناقص | ListingPatch، routes/updates، admin patches | GET /api/downloads/{slug}/updates | لانچر فقط نمایش لیست دارد نه به روزرسانی فایل؛ اولویت متوسط، سختی متوسط |
| بررسی سلامت فایل (Verify) | غایب | غایب | - | hash در DB | غایب؛ اولویت کم، سختی متوسط |
| محدودیت سرعت و زمانبندی | غایب | غایب | - | - | اولویت کم |
| ضد لینک دزدی / گیت حساب | پیاده شده | پیاده شده | token HMAC، require_scope read | SECRET_KEY یا DOWNLOAD_SIGNING_KEY | خوب؛ توکن به user.id و listing گره خورده؛ اولویت کم |

### D. جامعه (Community)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| انجمن و موضوع ها | ناقص و مرده | غایب | api/community.py، models CommunityTopic/Post؛ hooks.server.ts ریدایرکت /community به /downloads و /admin/community به /admin | community_* tables | بک اند و صفحه ها هست ولی مسیرها ریدایرکت شده اند؛ باید تصمیم گرفته شود فعال یا حذف کامل؛ اولویت متوسط، سختی کم |
| کامنت، پاسخ و ستاره کامنت | پیاده شده | ناقص | downloads.py comments، CommentStar، comment_guard | download_comments، comment_stars | خصوصی «فقط برای یک نفر» پیاده شده؛ اولویت کم |
| نقد و بررسی کامل | غایب | غایب | - | جدول reviews | جای کامنت خالی است؛ اولویت متوسط، سختی متوسط |
| راهنما و وبلاگ | پیاده شده | غایب | lib/guides.ts، lib/weblog.ts، routes/guides | فایل های ثابت | اولویت کم |
| گالری اسکرین شات و ویدیو | ناقص | غایب | gallery_media، video.py (آپارات/یوتیوب) | ListingGalleryMedia | آپلود ویدیو نیست؛ اولویت کم، سختی متوسط |
| اخبار/پچ نوت | پیاده شده | ناقص | ListingPatch، admin patch routes | listing_patches | اولویت کم |
| گزارش لینک خراب، بازخورد، تیکت پشتیبانی | پیاده شده | غایب | reports.py، feedback.py، support.py | reports، feedbacks، support_tickets | IDOR ها پوشش داده شده؛ اولویت کم |
| مدیریت و بازبینی (Moderation) | پیاده شده | غایب | admin.py، capability matrix، admin/downloads | audit_logs | پنل کامل؛ اولویت کم |
| ورکشاپ و مود جامعه | ناقص | غایب | submissions.py، uploads.py، services/upload_scan.py | content_submissions، submission_uploads | آپلود امن ناقص است (بخش ۵)؛ اولویت بالا، سختی زیاد |

### E. دوستان و چت (Friends & Chat)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| دوستان، کد دوستی و درخواست | غایب | پیاده شده | api/launcher_social.py، Launcher/src/social.rs و friends_ui.rs | launcher_friends (create_all موقت) | جدول ها migration ندارند؛ اولویت متوسط، سختی کم |
| وضعیت و playing | غایب | پیاده شده | launcher_presence | GET /api/launcher/social/state | لیست playing برای همه حساب ها نمایش داده می شود؛ حریم خصوصی ضعیف؛ اولویت متوسط، سختی کم |
| چت یک به یک | غایب | پیاده شده | launcher_chat، social.rs، chat_send/chat_history | فقط دوستان | گروهی غایب؛ rate limit ندارد؛ اولویت متوسط، سختی متوسط |
| دعوت به بازی و پارتی | غایب | پیاده شده | launcher_invites، launcher_parties | POST /invites، /party/join | /party/join بدون دعوت آزاد است و عضویت بررسی نمی شود؛ اولویت بالا، سختی کم |
| ویس چت | غایب | ناقص | Launcher/src/voice.rs (ADPCM 16k)، websocket در launcher_social.py | /api/launcher/voice/{room} | تست نشده، عضویت پارتی چک نمی شود، توکن در query string، بار روی API تک ورکر؛ اولویت متوسط، سختی متوسط |
| بلاک، گزارش و حذف دوست | غایب | ناقص | social.rs friend_remove | - | بلاک و گزارش غایب؛ اولویت متوسط، سختی کم |
| افراد اخیر و جستجوی بازیکن | غایب | غایب | - | - | اولویت کم |

### F. پروفایل ها (Profiles)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| صفحه عمومی عضو /member و /creator | پیاده شده | ناقص | routes/member/[public_id]، creator/[username]، downloads.py public_member | GET /api/members/{public_id}، /api/creators/{username} | اطلاعات حساس (ایمیل، نقش غیرعمومی، دستگاه) نشت نمی کند؛ اولویت کم |
| آواتار، بیو، بنر و رنگ (Pro) | پیاده شده | ناقص | account.py appearance، profiles.py، routes/account | PATCH /api/account/appearance، POST /appearance/image | تصاویر WebP و سقف حجم دارند؛ خوب؛ اولویت کم |
| نشان Pro و ستاره نقش | پیاده شده | پیاده شده | pro.py، ProBadge.svelte، RoleStar.svelte | users.is_pro، pro_expires_at | تغییر Pro فقط با owner_user و audit؛ خوب |
| نمایش دستاورد، کتابخانه، علاقه مندی و لول | پیاده شده | ناقص | public_member، profile_block achievements | - | لول قابل جعل از endpoint level؛ اولویت امنیتی متوسط |
| XP و لول | ناقص امنیتی | ناقص | services/xp.py، services/levels.py، account.py | users.xp، xp_events | POST /api/account/level مقدار xp و count را از کلاینت می پذیرد؛ بخش ۵ |
| حریم خصوصی نمایش لول | پیاده شده | غایب | show_level | PATCH /api/account/level | اولویت کم |
| آمار استیم (بازی ها، دستاوردها) | پیاده شده | غایب | services/steam_stats.py | STEAM_API_KEY و پروفایل عمومی | اگر پروفایل خصوصی باشد وضعیت private؛ نیاز کلید |
| آیتم های تزئینی و قاب تجاری | غایب | غایب | - | - | وابسته به R8؛ اولویت کم |

### G. ورکشاپ (Workshop)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| آپلود مود/فارسی ساز | ناقص | غایب | routes/submit، ModUploadPanel/UploadPanel، submissions.py، uploads.py، upload_scan.py | POST /api/uploads، /api/submissions | سیاست فعلی exe را مجاز می کند و AV fail-open است؛ اولویت بالا، سختی متوسط |
| مرور و جستجوی مود | پیاده شده | پیاده شده | downloads directory، kind=mod/localization | GET /api/downloads | ورکشاپ مستقل نیست؛ اولویت کم |
| نسخه بندی، تاریخچه و وابستگی مود | ناقص | غایب | ListingEdition و patches | listing_editions/patches | نسخه بندی نسخه بازی هست، نه نسخه مود با changelog و dependency؛ اولویت متوسط، سختی متوسط |
| اشتراک و دنبال کردن | ناقص | غایب | ListingFavourite | - | subscribe واقعی و نوتیف غایب؛ اولویت کم |
| امتیاز، کامنت و گزارش | پیاده شده | ناقص | comments، ratings، reports | - | اولویت کم |
| قرنطینه، بازبینی و تایید انسانی | پیاده شده | غایب | upload_scan.py، admin submissions | submission_uploads.verdict | ساختار خوب؛ AV و exe مشکل دارد؛ اولویت بالا |
| فروش فارسی ساز (قیمت و لینک خرید منبع) | پیاده شده | غایب | price_toman، buy_url | ستون price_toman | فروش درون سایت نیست؛ اولویت کم |
| مجموعه های ورکشاپ | ناقص | غایب | collections | - | مجموعه شخصی هست، مجموعه ورکشاپ نه؛ اولویت کم |

### H. اورلی (Overlay)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| اورلی درون بازی، FPS، اسکرین شات، چت و دوستان روی بازی | غایب | غایب | - | هوک گرافیکی (D3D/OpenGL/Vulkan) در لانچر | اولویت پایین، سختی زیاد، ریسک ضد تقلب؛ فعلا نامناسب. اسکرین شات فقط از طریق وب سایت/گالری هست |

### I. مولتی پلیر (Multiplayer)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| دعوت، پارتی و کد اتاق | غایب | پیاده شده | launcher_social.py، social.rs | launcher_parties | عضویت پارتی بررسی نمی شود؛ اولویت بالا، سختی کم |
| صدا (Voice) | غایب | ناقص | voice.rs، websocket سرور | /api/launcher/voice/{room} | تست نشده و بدون کنترل عضویت؛ اولویت متوسط، سختی متوسط |
| LAN و آفلاین با شبیه ساز استیم | نامناسب | ناقص | gamecfg.rs (steam_settings/account_name/steam_appid)، Goldberg/OnlineFix/RUNE/CODEX | local | در حال کار در job لانچر؛ ناهماهنگی با دستور مالک: از Bazitory GSE Automation 1.0.2 و مکانیزم LAN استفاده شود و Virtual LAN اجباری نباشد؛ اولویت متوسط، سختی متوسط |
| Matchmaking و سرور اختصاصی | غایب | غایب | - | - | اولویت کم، سختی زیاد |
| Remote Play Together | غایب | غایب | - | - | نامناسب/اولویت کم |

### J. تنظیمات (Settings)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| تنظیمات حساب (پرفایل، ظاهر، دستگاه ها، توکن ها، اتصال ها) | پیاده شده | ناقص | routes/account، account.py، sessions.py | /api/account/* | اولویت کم |
| تنظیمات لانچر (مسیر دانلود، زبان، تم، آپدیت) | نامناسب | پیاده شده | main.rs cfg، gamecfg.rs | local | مستندسازی لانچر عقب است؛ اولویت کم |
| زبان و RTL | پیاده شده | پیاده شده | locale fa/en در سایت؛ shaping.rs در لانچر | - | اولویت کم |
| تم تیره/روشن | ناقص | ناقص | app.css/glass-dusk/ritro-design-system-r1.css؛ تم لانچر patch | - | CSSهای موازی؛ محدوده ChatGPT؛ اولویت متوسط |
| کنترلر و remap | غایب | غایب | - | - | اولویت کم |
| حریم خصوصی (پروفایل، فعالیت، دوستان) | ناقص | غایب | فقط show_level | - | اولویت متوسط، سختی متوسط |
| محدودیت پهنای باند و زمانبندی دانلود | غایب | غایب | - | - | اولویت کم |

### K. اعلان ها (Notifications)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| مرکز اعلان درون برنامه | غایب | غایب | - | جدول notifications | اولویت متوسط، سختی متوسط |
| اعلان آپدیت لانچر | نامناسب | پیاده شده | main.rs check_update (GitHub Releases) | local | خوب |
| اعلان دوستی، دعوت و پیام | غایب | ناقص | social_state unread و invites | polling | فقط polling وضعیت؛ push و toast ماندگار ندارد؛ اولویت متوسط، سختی متوسط |
| اعلان پاسخ کامنت و نظر | غایب | غایب | - | - | اولویت متوسط، سختی کم |
| ایمیل (تایید/بازیابی) | پیاده شده | نامناسب | auth.py SMTP | - | فقط ایمیل های امنیتی؛ اعلان محصولی ندارد؛ اولویت کم |
| وب پوش (PWA) | ناقص | غایب | pwa.ts، sw.js | webpush keys | PWA هست، push نیست؛ اولویت کم |
| اعلان تلگرام | پیاده شده | نامناسب | telegram_channel، telegram_admin | TelegramOutbox | فقط کانال انتشار؛ اولویت کم |

### L. حساب، امنیت و حریم خصوصی (Account/Security/Privacy)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| ورود GitHub، Steam، Google، تلفن، رمز | پیاده شده | پیاده شده | auth.py، github.py، steam.py، google.py، phone_auth.py، otp_flow.py، auth_guard.py | auth_flows، phone_otps | محدودیت oauth-first و state یکبارمصرف؛ خوب |
| نشست ها، دستگاه ها و خروج از همه | پیاده شده | پیاده شده | sessions.py، account.py devices | sessions | سقف ۳۶۵ روز مطلق، ۱۲۰ روز بیکاری، ۱۰ دستگاه؛ خوب |
| توکن API لانچر و اسکوپ | پیاده شده | پیاده شده | api_tokens.py | api_tokens | اسکوپ read/rate/comment/favourite/report؛ ops فقط با init; خوب |
| لاگ امنیتی | پیاده شده | غایب | security-log، audit_logs | audit_logs | خوب |
| 2FA | غایب | غایب | - | - | اولویت متوسط، سختی متوسط |
| حذف حساب و خروج داده | غایب | غایب | - | - | اولویت متوسط، سختی متوسط |
| نقش ها و ماتریس قابلیت | پیاده شده | غایب | roles.py، admin.py capability | admin_capabilities | تغییر نقش فقط با capability manage_staff؛ owner فقط از GitHub ID؛ خوب |
| Pro | پیاده شده | ناقص | pro.py، admin.py owner/users/{id}/pro | users.is_pro | فقط owner_user و audit؛ خوب |
| جزئیات امنیتی کامل | - | - | - | - | بخش ۵ همین سند |

### M. کیف پول، بازار و اقتصاد RP (Wallet/Market/Economy)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| کیف پول RP و تاریخچه | غایب (برنامه ریزی شده) | غایب | لایه فروشگاه در R1-lite حذف شد (migration 0047) | rp_wallets، rp_ledger | باید از صفر ساخته شود؛ اولویت R8، سختی زیاد |
| گیفت کارت و شارژ | غایب | غایب | - | gift_cards | هش یکبارمصرف، انقضا، rate limit؛ اولویت R8 |
| بازار خرید و فروش اقلام | غایب | غایب | - | market_items/orders | بدون وابستگی به Charm/Achievement/Level؛ اولویت R8 |
| خرید اتمیک و ضد تقلب | غایب | غایب | - | تراکنش DB و ledger | قواعد دقیق در بخش ۵.۹؛ اولویت بالا برای R8 |
| پنل ادمین RP | غایب | غایب | - | - | فقط owner، audit کامل؛ اولویت R8 |

نام گذاری اجباری: RP (Ritro Point) در همه متن ها، جدول ها، APIها و رابط کاربری. هیچ جا RC نوشته نشود.

### N. کنترلر (Controller)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| پشتیبانی و تنظیم کنترلر | غایب | غایب | - | - | بازی ها خودشان پشتیبانی دارند؛ تنظیم لانچر اولویت پایین، سختی متوسط |
| remap و پروفایل کنترلر | غایب | غایب | - | - | اولویت پایین |

### O. کلاد و همگام سازی بین دستگاه ها (Cloud/Cross-device)

| قابلیت | سایت | لانچر | فایل و وابستگی | API/DB لازم | مشکل، اولویت و سختی |
|---|---|---|---|---|---|
| سینک حساب (کتابخانه، علاقه مندی، دستاورد، سطح) | پیاده شده | ناقص | account.py، achievements.py، xp.py | users.xp، achievements، favourites | سطح و دستاورد از کلاینت اعتماد می شود؛ اولویت متوسط، سختی متوسط |
| سینک سیو بازی (Cloud Saves) | غایب | ناقص | gamecfg.rs «فرستادن سیو به گیت هاب» | نیاز API/ریپو اختصاصی | فعلا زیپ دستی به گیت هاب؛ رمزنگاری، نسخه و سهمیه ندارد؛ اولویت متوسط، سختی متوسط |
| همگام وضعیت دانلود و نصب بین دستگاه ها | غایب | غایب | - | - | اولویت کم |
| همگام تنظیمات | پیاده شده | ناقص | account appearance، api | - | اولویت کم |

## ۴. تکراری ها، نیمه کاره ها و تناقض ها

1. CSS موازی: src/app.css، glass-dusk.css و glass-dusk-2 تا 6، card-hover.css و ritro-design-system-r1.css. در +layout.svelte فقط r1 ایمپورت می شود. فایل های قدیمی مرده اند و باید یا حذف شوند یا ChatGPT صریحا تصمیم بگیرد. مرز محدوده در PALLY-COORDINATION ثبت شد.
2. انجمن سایت: API و جدول ها و کامپوننت ها هستند ولی hooks.server.ts مسیر /community را به /downloads و /admin/community را به /admin ریدایرکت می کند. یا باید کامل برگردد یا API و صفحه ها حذف شوند تا بک اند مرده نماند.
3. wishlist لانچر (store.rs) با کتابخانه سایت (ListingFavourite) یکی نیست و سینک نمی شود.
4. دو سیستم لول/XP: award در سرور و endpoint /account/level که xp کلاینت را می پذیرد. باید یکی شود و سرور مرجع باشد.
5. ایمپورت محتوا: steam_crawler، auto_import، link_import، import_mods و gb_pipeline همپوشانی دارند؛ مسیر ارجح باید یکی شود.
6. تلگرام: سیاست مالک پست های تلگرام را bot-only می خواهد و tgpost_hide اضافه شده؛ ولی publish_listing و moderate_download هر دو telegram_channel.post_listing را صدا می زنند. باید فقط برای مجوز محتوای سایت باشد و برای پست های کانال خاموش بماند.
7. لانچر: دو مسیر نصب (installer.iss و ritro-launcher.nsi)، بسته portable جدا، job PySide6 متوقف شده و Rust egui ادامه دارد؛ README ها با کد هم خوان نیستند.
8. launcher_social جدول هایش را با create_all در زمان درخواست می سازد، نه alembic؛ خطر تناقض و نبود کنترل schema.
9. سند FEATURES-100x6-FA با این سند همپوشانی دارد؛ این سند مرجع وضعیت فعلی و نقشه راه است.
10. نام واحد پول: در درخواست قبلی RC آمده بود؛ مرجع RP است.
11. مولتی پلیر: job در حال اجرا Virtual LAN (ZeroTier) را اضافه می کند ولی دستور مالک استفاده از Bazitory GSE Automation 1.0.2 / LAN بدون Virtual LAN اجباری است؛ قبل از تکمیل باید تصمیم و هماهنگی شود.

## ۵. آدیت امنیتی (اولویت مالک ۱۴:۱۵)

هدف: کاربر عادی نتواند نقش، Pro، موجودی RP یا داده دیگران را تغییر دهد، و نتواند بدافزار روی سرور بکارد.

### ۵.۱ کنترل های مثبت تایید شده

- نقش و Pro: تغییر نقش در admin.py فقط با capability manage_staff/manage_users؛ نقش owner فقط با GitHub numeric ID؛ Pro فقط owner_user؛ همه با audit_logs. pally ops فقط با توکن اسکوپ ops و کاربر admin/owner؛ bot sync با hmac.compare_digest؛ توکن ها فقط هش sha256 دارند.
- مسیرهای ادمین با current_user (کوکی) محافظت می شوند و توکن Bearer هرگز مسیر ادمین را باز نمی کند (deps.py).
- CORS دقیق روی origin سایت، رد مبداهای نامعتبر برای متدهای تغییردهنده، هدرهای امنیتی، docs خاموش در production، اعتبارسنجی اجباری تنظیمات production (SECRET_KEY، COOKIE_SECURE، PostgreSQL).
- باگ های IDOR بررسی شد: پروفایل/نشست/توکن/کالکشن/تیکت پشتیبانی/کامنت خصوصی همگی owner check دارند؛ lookup_user فقط تطابق دقیق است؛ collections ویرایش و حذف فقط سازنده.
- گیت دانلود: توکن HMAC کوتاه عمر، گره خورده به user و listing، path traversal در _safe_key و local_file بسته شده؛ StaticFiles مسیرهای downloads و quarantine را ۴۰۴ می کند.
- آپلود تصویر: Pillow verify، تبدیل WebP، سقف حجم و پیکسل، نام تصادفی یا هش؛ path traversal در media NAME_RE.
- SSRF: url_guard با بررسی IP عمومی و ریدایرکت؛ image_mirror از آن استفاده می کند.

### ۵.۲ یافته S1 (بالا) اسکن آنتی ویروس fail-open

- مسیر: app/services/upload_scan.py (scan_with_clamav، configured_virustotal_key، _scan_stream)، Dockerfile.
- مشاهدات: اگر clamscan روی کانتینر نباشد (در Dockerfile نصب نشده) و VIRUSTOTAL_API_KEY خالی باشد، فایل فقط با بررسی ساختاری zip وضعیت clean می گیرد. یعنی zip/rar/7z حاوی بدافزار مسدود نمی شود.
- اصلاح انجام شده در این پاس (app/api/uploads.py): 1) fail-closed: اگر verdict clean باشد و هیچ موتور آنتی ویروسی جواب نداده باشد، verdict به suspicious تغییر می کند با دلیل antivirus_unavailable. با env UPLOAD_REQUIRE_AV=0 قابل خاموش کردن اضطراری است. 2) پسوند exe در endpoint آپلود مستقیم رد می شود.
- کار باقی مانده سرور: نصب clamav (یا سرویس clamd) در کانتینر API و اجرای freshclam، یا تنظیم VIRUSTOTAL_API_KEY. تا آن زمان آپلودهای کاربر با پیام روشن رد می شوند (fail-closed).

### ۵.۳ یافته S2 (بالا) exe در اسکنر مجاز است

- مسیر: app/services/upload_scan.py: ALLOWED_EXTENSIONS = (".zip", ".rar", ".7z", ".exe")، خطوط مربوط به MAGIC_SIGNATURES و تست tests/test_r108_upload_scan_pure.py.
- تناقض با سیاست مالک: «زیپ ساده بدون exe». در endpoint آپلود تازه exe رد می شود، ولی سرویس اسکنر و تست باید به روز شوند: حذف .exe از ALLOWED_EXTENSIONS و به روزرسانی تست. برای داخل zip، exe/msi/dll/scr همین الان suspicious است؛ برای سیاست «بدون exe» باید exe داخل آرشیو هم سخت گیرانه تر یا صریحا مسدود شود (مگر مورد استثنا با تایید انسانی).

### ۵.۴ یافته S3 (متوسط) داده پیشرفت از کلاینت اعتماد می شود

- مسیر: app/api/account.py POST /api/account/level. هر کاربر وارد شده می تواند xp بزرگ (مثلا ۱۰^۹) و level هماهنگ بفرستد و user.xp = max(stored, data.xp) ثبت می شود؛ achievements_count و games_count هم از کلاینت می آید. achievements/sync هم داده کلاینت را ثبت می کند.
- اثر: جعل لول و آمار پروفایل و دستاورد. تا وقتی RP یا قابلیت ویژه به لول/دستاورد وابسته نشود اثر دسترسی ندارد، ولی خلاف «client-trusted fields» است.
- اصلاح پیشنهادی: منبع XP فقط xp_events سرور باشد؛ endpoint level یا حذف شود یا فقط delta محدود روزانه (سقف xp روزانه ۱۰۰) را بپذیرد؛ برای آفلاین لانچر، لانچر رخدادهای تاییدپذیر ارسال کند یا امضای بسته؛ دستاوردها در UI با برچسب «خودگزارشی» نمایش داده شوند.

### ۵.۵ یافته S4 (متوسط) API دوستان/چت/ویس لانچر

- مسیر: app/api/launcher_social.py (جدید، v1.0.21+).
- مشکلات: 1) party_join هر حساب وارد شده با کد اتاق می تواند عضو شود یا اتاق بسازد بدون دعوت؛ 2) party_state و websocket /voice/{room} عضویت پارتی را بررسی نمی کنند؛ 3) _ws_auth انقضای نشست و is_active را چک نمی کند؛ 4) توکن در query string آدرس WS قرار می گیرد و در لاگ nginx/پروکسی ثبت می شود؛ 5) لیست playing همه کاربران برای هر حساب برمی گردد؛ 6) _find_user با id عددی می تواند کاربران را شمارش کند؛ 7) جدول ها با create_all در زمان درخواست ساخته می شوند نه alembic؛ 8) rate limit ندارد.
- اصلاح پیشنهادی: عضویت پارتی اجباری برای join/state/voice، دعوت محور شدن join، احراز هویت WS با هدر یا اولین پیام (نه query)، بررسی expires_at/last_seen/is_active، محدود کردن playing به دوستان، جلوگیری از شمارش id، انتقال جدول ها به alembic، rate limit روی social و voice و سقف اتاق ها.

### ۵.۶ یافته S5 (متوسط) سطح اجرای فایل و دانلود میزبان

- مسیر: upload_scan.py release_clean_upload و safe_download_name؛ download_gate.py؛ Dockerfile.
- مشاهدات: مسیر downloads از StaticFiles و frontend پوشش داده شده است و سرویس فقط با توکن می دهد؛ ولی نام فایل ذخیره شده پسوند اصلی را نگه می دارد و سرور دانلود remote (PCOMA/nginx جدا) باید خودش اجرای اسکریپت و دسترسی مستقیم را ببندد. راهنماهای storage_gate در repo هست.
- اصلاح: در release فقط پسوندهای مجاز (zip/rar/7z) بمانند؛ نام ذخیره شده بدون دستکاری پسوند؛ هدر Content-Disposition: attachment و X-Content-Type-Options: nosniff تضمین شود؛ روی سرور remote هم deny اجرای php/cgi و دسترسی مستقیم به پوشه Download بررسی شود.

### ۵.۷ یافته S6 (متوسط) گروه های آپلود و عضویت اجباری

- مسیر: app/api/groups.py (add_group_member)، services/groups.py can_upload. یک سرگروه گروه تاییدشده می تواند هر حساب فعال را بدون رضایت عضو کند. فعلا publish فقط با capability publish_listings است (در main فعلی درست شده) ولی مسیر آپلود submissions و uploads برای اعضای گروه باز است.
- اصلاح: دعوت دوطرفه یا تایید کاربر برای عضویت؛ بررسی capability مناسب برای تایید گروه؛ ثبت audit.

### ۵.۸ یافته S7 (کم) شمارش کلیک و رایانش

- POST /api/downloads/{slug}/click و /go برای مهمان هم قابل افزایش download_count هستند (rate limit 600 در ساعت). اصلاح: شمارش یکتا بر اساس نشست یا توکن.

### ۵.۹ الزامات اتمیک اقتصاد RP (برای R8)

- هیچ endpoint اقتصاد RP الان وجود ندارد (حذف در R1-lite). هر پیاده سازی آینده باید این ها را داشته باشد:
  - баланс در جدول rp_wallets فقط با UPDATE شرطی (balance = balance - price WHERE balance >= price) یا SELECT FOR UPDATE در یک تراکنش؛
  - دفتر کل double-entry (rp_ledger) با هر تغییر و کلید idempotency برای جلوگیری از دوباره خوردن درخواست؛
  - قیمت و مقدار فقط از سرور؛ هیچ فیلد قیمت/موجودی از کلاینت پذیرفته نشود؛
  - خرید اتمیک: کسر موجودی، مالکیت آیتم، ثبت ledger و audit در یک تراکنش؛ اگر هر مرحله شکست خورد rollback کامل؛
  - گیفت کارت: ذخیره فقط هش، یکبارمصرف، انقضا، rate limit سخت؛
  - پنل ادمین RP فقط owner با audit؛
  - بدون وابستگی Charm/Achievement/Level: هیچ قابلیت ویژه یا تخفیف بازار به لول یا دستاورد وابسته نباشد؛
  - تست های همزمانی (race) و تست تلاش برای منفی کردن موجودی، تغییر role/is_pro در بدنه، و IDOR.

## ۶. آدیت سئو و سرچ کنسول (درخواست ۱۴:۳۹)

وضعیت فعلی کد (بررسی شد):

- Seo.svelte: تگ title، description، keywords، canonical، robots، hreflang fa-IR/en/x-default، og:site_name=Ritrohub، og/twitter card و JSON-LD را می سازد.
- lib/seo.ts: webSiteLd با @id #website و alternateName Ritrohub، organizationLd با @id #organization و logo 512x512 (BRAND_LOGO=/assets/brand/website/ritrohub-tile-512.webp) و sameAs و email پویا، itemListLd برای صفحه اصلی.
- صفحه اصلی: title «ریتروهاب | بازی، مود و فارسی ساز با لینک سایت منبع»، description و keywords فارسی آماده؛ jsonld شامل WebSite + Organization + ItemList.
- app.html: meta google-site-verification موجود، favicon های 32/48/96 و apple-touch-180 و manifest؛ favicon.ico هم در static هست.
- sitemap.xml: صفحه اصلی، downloads، tags، bot، support، guides، about، rules، collections، github، راهنماها، برچسب ها، همه لیستینگ های تایید شده و صفحه updates پرپچ؛ robots.txt هم Sitemap را معرفی می کند.

اصلاح انجام شده: لینک rel=icon به /favicon.ico در app.html اضافه شد تا مرورگرها و خزنده گوگل لوگوی واقعی را قطعی ببینند. پیشنهاد اصلاح بعدی (نیاز به تایید ChatGPT چون در محدوده CSS نیست): مطمئن شو نام برند در site content (brand.name/description/logo) همان نام جدید و لوگوی PNG 512 باشد تا Organization همان را بخواند.

کارهایی که فقط خود مالک در Google Search Console می تواند بکند (pally به حساب Search Console دسترسی ندارد):

1. ورود به search.google.com/search-console با همان حسابی که meta تایید در app.html برایش ثبت شده.
2. بخش Sitemaps: ثبت https://ritrohub.ir/sitemap.xml (اگر قبلا ثبت شده، Resubmit).
3. بخش URL Inspection: درخواست ثبت https://ritrohub.ir/ برای Indexing.
4. بررسی Rich Results Test برای Organization و WebSite و Breadcrumb.
5. اگر نام نمایشی قدیمی دیده می شود: Site name در Search Console از og:site_name و Organization خوانده می شود؛ بعد از ثبت و ایندکس، در ۴۸ تا ۷۲ ساعت به روز می شود.

## ۷. نقشه راه مرحله ای R1 تا R10

| مرحله | هدف | خروجی ها | وابستگی | معیار پذیرش | تخمین |
|---|---|---|---|---|---|
| R1 | هویت طراحی و سیستم طراحی | تکمیل DESIGN-SYSTEM و ritro-design-system-r1.css؛ یکدست کردن همه صفحه ها؛ حذف CSS مرده | محدوده CSS فقط ChatGPT؛ مارک آپ Pally | یک CSS فعال، بدون شکستن کلاس های موجود، تم تیره/روشن و فونت درست | ۳ تا ۵ روز |
| R2 | فروشگاه و صفحات بازی | صفحه بازی کامل (مدیا، نسخه ها، نیازمندی، نقد)، فیلتر سبک سرور، حذف بخش های بدون داده | R1 | صفحه بازی استیم گونه و سریع؛ بدون ردیف تکراری؛ تست موبایل | ۵ تا ۷ روز |
| R3 | کتابخانه و دانلود | کتابخانه متحد، مدیر دانلود سایت، verify، آرشیو، مسیر امن دانلود | R2 | دانلود با توکن، ادامه، تست remote server و بار سرور | ۵ تا ۸ روز |
| R4 | حساب و پروفایل | پروفایل، Pro، دستاورد، لول سرور محور، تنظیمات حساب و حریم خصوصی | S3 اصلاح شده | هیچ فیلد حساسی از کلاینت پذیرفته نشود؛ تست دسترسی | ۴ تا ۶ روز |
| R5 | دوستان، چت و اعلان ها | انتقال social به alembic، امنیت پارتی/ویس، مرکز اعلان سایت و لانچر | R4 | تست دو حساب، عضویت اجباری، بدون توکن در URL | ۶ تا ۸ روز |
| R6 | جامعه و ورکشاپ | تصمیم انجمن، ورکشاپ مود، نسخه بندی، آپلود امن با AV | S1/S2 | آپلود امن fail-closed، بازبینی، بدون exe | ۸ تا ۱۰ روز |
| R7 | مولتی پلیر و اورلی | GSE/LAN بر اساس Bazitory 1.0.2 بدون Virtual LAN اجباری؛ overlay اختیاری سبک | هماهنگی job لانچر | تست LAN دو دستگاه؛ بار پایین سرور؛ حریم خصوصی | ۱۰ تا ۱۴ روز |
| R8 | اقتصاد RP | کیف پول RP، دفتر کل، بازار، گیفت کارت، پنل ادمین | R4 امنیت و تست | خرید اتمیک و تست همزمانی؛ بدون وابستگی به لول/دستاورد؛ همه RP | ۱۰ تا ۱۵ روز |
| R9 | امنیت، حریم خصوصی، تنظیمات | اعمال S1 تا S7، 2FA، حذف حساب، خروج داده، تنظیمات و rate limit ها | R8 | تست نفوذ پایه، تست IDOR، CI سبز | ۵ تا ۸ روز |
| R10 | یکپارچگی و تست | E2E سایت/لانچر/API، smoke test، دیپلوی، پایش، مستندات نهایی | همه | همه مسیرها تست شده، مانیتورینگ و بکاپ | ۵ تا ۷ روز |

## ۸. تصمیم های لازم از مالک

1. سرنوشت انجمن سایت: فعال شود یا کد و API حذف شود؟
2. منبع XP/لول: سرورمحور شود و لانچر رخداد بفرستد، یا endpoint level حذف شود؟
3. آپلود: با فعال شدن fail-closed تا نصب ClamAV یا تنظیم VirusTotal، آپلودها رد می شوند؛ نصب روی سرور انجام شود؟
4. مولتی پلیر: Bazitory GSE Automation 1.0.2 مبنا باشد؛ کار ZeroTier در job لانچر متوقف یا اختیاری شود؟
5. اقتصاد RP: دامنه دقیق بازار (فقط تزئینی یا فروش فارسی ساز)، مقیاس، درگاه پرداخت.

## ۹. فایل های کلیدی بررسی شده

- سایت: src/routes/*، src/lib/components/*، src/lib/seo.ts، src/lib/components/Seo.svelte، src/app.html، src/routes/sitemap.xml، src/routes/robots.txt، src/hooks.server.ts
- بک اند: app/main.py، app/api/*.py (۴۲ روتر)، app/core/security.py، app/core/production.py، app/core/rate_limit.py، app/services/roles.py، accounts.py، auth_guard.py، sessions.py، api_tokens.py، pro.py، upload_scan.py، download_gate.py، url_guard.py، image_mirror.py، bot_sync.py، launcher_social.py، pally_ops*.py، models/models.py
- لانچر: Launcher/src/main.rs، steamui.rs، store.rs، library.rs، download.rs، install.rs، gamecfg.rs، detect.rs، achievements.rs، steam.rs، social.rs، friends_ui.rs، voice.rs، api.rs
- تست ها: ۷۵ فایل تست در tests از جمله test_r108_upload_scan_pure.py و test_xp.py
