# پوشش و جاهای مانده — بازبینی متن‌های فارسی سایت و لانچر Qt: چه چیزی بازبینی شده، چه چیزی نه

تاریخ: 2026-12-24 (تهران) — Pally
مبنا: main در head `66075009434773a362748911666c7155d7aa778c` (2026-12-24 18:01Z = 21:31 تهران). مرجع مقایسه: درخت فایل‌های کامیت مبنای دور اول `d1f8cf68d36e58eb549fbb44c75acfb2c5cb2d7b` (2026-12-23 09:38Z).

روش: فهرست فایل‌های main از آرشیو main خوانده شد (۱۲۰۰ فایل). همهٔ ۹۲ فایل `.svelte` سایت و ۴۹ فایل `.py` داخل `LauncherQt` (به‌جز تست‌ها) از main اسکن شد. برای اینکه معلوم شود بعد از دور اول چه چیزی عوض شده، sha بلاب هر مسیر بین دو درخت مقایسه شد: ۵۶ فایل ویرایش و ۱۷۵ فایل تازه. از سایت فقط ۱۲ فایل `.svelte` (۱۱ ویرایش، ۱ تازه: `login/+page.svelte`). همه‌چیز از کد است؛ سایت در مرورگر و لانچر روی ویندوز اجرا نشد.
نشانه‌گذاری: نیم‌فاصله (ZWNJ) در متن فعلی با ⟨z⟩؛ در پیشنهادها نیم‌فاصله نیست. هر چیزی که از کد قابل اثبات نبود «تأییدنشده» علامت خورده.

---

## خلاصه

- **پوشش سایت کامل است، ولی به‌صورت جمعی:** همهٔ `.svelte`های موجود در `d1f8cf6` در دور اول خوانده شده‌اند و از آن به بعد فقط ۱۲ فایل دست خورده؛ ۵ تای متن‌دار در دور ۲/۳ و سند دور دوم (text-sweep2) بازبینی شده‌اند و ۶ تای دیگر فقط عکس یا import CSS عوض کرده‌اند. پس هیچ متن دیده‌شدهٔ جدیدی روی main بدون بازبینی نمانده.
- **آنچه جا مانده صفحه‌های بدون بازبینی اختصاصی است:** ۳۰ کامپوننت در هیچ سندی به نام نیامده‌اند؛ ۴ صفحهٔ پنل (`admin/analytics`، `admin/bot-files`، `admin/github-projects`، `admin/inbox`) در هیچ سندی نیامده‌اند و ۹ صفحهٔ پنل دیگر فقط به نام منو یا یک اشارهٔ عمومی دیده شده‌اند؛ مسیرهای `/tags/[slug]`، `/collections/[slug]`، `/downloads/[slug]`، `/downloads/[slug]/updates`، `/[slug]/[kind]/[id]/updates` و `/submit`، `/bot` سند اختصاصی ندارند.
- **لانچر Qt کامل بعد از دور اول ساخته شده** و بازبینی‌اش پراکنده است: ۱۵ فایل `.py` در هیچ سندی نیامده‌اند. مهم‌تر: **۱۲۸ خط متن فارسی بیرون از `i18n.py`** هست (۲۱ نیم‌فاصله در ۶ فایل) که با عوض کردن زبان (fa/en/ru) ترجمه نمی‌شوند.
- **نیم‌فاصله روی main:** سایت هنوز ۱۵۰۷ نیم‌فاصله در ۶۸ فایل `.svelte` دارد (دور اول ۲۲۷۰ در سایت و لانچر Rust شمرده بود؛ اعمال نشده). `i18n.py` لانچر Qt هنوز صفر است. بیرون از آن ۲۱ نیم‌فاصله در ۶ فایل مانده.
- لانچر قدیمی Rust (`Launcher/src/*.rs`) هم روی main مانده و ۸ فایلش بعد از دور اول عوض شده‌اند بدون بازبینی متن دوم.

---

## ۱) سندهای قبلی چه چیزی را پوشاندند

| سند | مبنا | پوشش |
|---|---|---|
| `docs/UI-TEXT-FA.md` | d1f8cf6 (۲۳ دسامبر) | همهٔ `.svelte`های `src/routes` و `src/lib/components` (عمومی و admin) خوانده شد؛ یافته‌های ردیفی برای ۲۴ کامپوننت نام‌برده + بخش‌های صفحه‌محور (هدر، خانه، دانلودها، صفحه آیتم، کارت‌ها، کتابخانه، حساب/پروفایل، ورود، افزودن ماد، ربات، درباره/قوانین/پشتیبانی، پنل مدیریت (۶ ردیف)، خطا/خالی، SEO، ۱۸+). لانچر آن موقع Rust بود. |
| `docs/PAGES-REVIEW-FA.md` | d1f8cf6 | سلسله‌مراتب صفحه‌به‌صفحه: `/`، `/downloads`، صفحه آیتم، ماد/فارسی‌ساز، `/account/library`، `/account`، `/admin` (سطح ناو و داشبورد)، `/about`، `/rules`، `/support` + جدول کوتاه برای `/guides`، `/guides/[slug]`، `/collections`، `/tags`، `/github`، `/auth`، ۴۰۴ و سه صفحهٔ `member/creator/group`. |
| `feedback/pals-ritropeak-round2.md` | ۶۸ab1a3..880bcad | `SiteBackground`، `+error`، `+layout`، تصویر ۴۰۴، sw، لاگین لانچر (Rust) و بازبینی Qt v0.3.2 با اسکرین‌شات: `widgets.py`، `steam_chrome.py`، `i18n.py`، `theme.py`، `smoke_test.py`، `pages/account|shop|settings|friends|steam_library|steam_game|minecraft`. |
| `feedback/pals-ritropeak-round3.md` | v0.3.5 (e1fa954) + سایت بعد از دور ۲ | فیکس‌های ۴۰۴/کاشی/sw و بازبینی لانچر v0.3.5؛ `main_window.py`، `cover_loader.py`، `async_util.py`، `config.py`، `license.py` و تست‌ها. |
| `feedback/pals-ritropeak-text-sweep2.md` | d4cdbf8..508dc23 | متن‌های تازه/تغییریافته: `member/[public_id]`، `account`، بخش اچیومنت `ListingPage`، صفحهٔ تازهٔ `/login`، ۴۰۴، و لانچر: `store.py`، `steam_library.py`، `steam_chrome.py`، `steam_game.py`، کلیدهای لایسنس `i18n.py`. |
| `docs/CRAWLER-TEXT-FA.md` | ۲۳ دسامبر | متن‌های انگلیسی کراولر استیم و ترجمه؛ فقط چند صفحهٔ admin (downloads، auto-import، owner) را از نظر برچسب‌های انگلیسی دید، نه متن فارسی. |

---

## ۲) سایت: چه چیزی جا مانده

### ۲.۱ فایل‌هایی که بعد از دور اول عوض شدند

از ۱۲ فایل `.svelte` تغییرکرده:
- **متن‌دار و بازبینی‌شده:** `member/[public_id]/+page.svelte` و `account/+page.svelte` (sweep2)، `ListingPage.svelte` (sweep2)، `+error.svelte` (round2/round3/sweep2)، `login/+page.svelte` (تازه؛ sweep2).
- **فقط عکس/import، بدون تغییر متن (دیف خوانده شد):** `ListRow.svelte`، `SteamHero.svelte`، `StoreTopChart.svelte`، `StoreWideTile.svelte` (همه فقط `cardCover`/`cardWide` برای آدرس عکس)، `+layout.svelte` (فقط importهای CSS)، `+page.svelte` (فقط آدرس عکس‌های استیم در `heroLogoCandidates`/`covers`). هیچ رشتهٔ فارسی در این ۶ فایل عوض نشده.
- فایل‌های غیر svelte که عوض شدند و متن دارند: `app.html`، `api.ts`، `hooks.server.ts`، `lib/cardArt.ts` (فقط مسیر عکس)، `static/sw.js`؛ متن رابط این‌ها بازبینی نشده تا جایی که در اسناد آمده (مثلاً `api.ts` نگاشت خطای انگلیسی به فارسی در UI-TEXT فقط نام برده شد).

### ۲.۲ کامپوننت‌های بدون نام در هیچ سند (۳۰)

فقط مشمول جملهٔ کلی دور اول («همه خوانده شد») هستند؛ یافتهٔ ردیفی درباره‌شان ثبت نشده:
`CommentStar`، `CoverCollage`، `GameTag`، `GlassHub`، `HomeRow`، `KindWord`، `ProBadge`، `RecentViews`، `RoleStar`، `SaveButton`، `Seo`، `StarRating`، `StartHere`، `SteamList`، `SteamRow`، `StoreBigRow`، `StoreBoxShelf`، `StoreCategoryRow`، `StoreWideGrid`، `Switch`، `TopPicks`، و ۹ کامپوننت پنل: `AdminShell`، `CompaniesPanel`، `DraftsPanel`، `FeedbackPanel`، `GroupsPanel`، `MediaPanel`، `Pager`، `ReportsPanel`، `SupportPanel`.

از این‌ها متن دیده‌شده دارند: `GlassHub` (دکمه‌ها و دیوار کاورها)، `StartHere`، `RecentViews`، `TopPicks`، `StoreCategoryRow`، `StoreWideGrid`، `SteamList`، `HomeRow`، `CommentStar`، `RoleStar`، `ProBadge`، `GameTag`، `Seo`، `KindWord` و همهٔ ۹ کامپوننت پنل؛ `Switch` / `SaveButton` / `CoverCollage` بدون متن.

### ۲.۳ صفحه‌ها و مسیرهای بدون سند اختصاصی

- **پنل:** `admin/analytics`، `admin/bot-files`، `admin/github-projects`، `admin/inbox` در هیچ سندی نیامده‌اند. بقیه (`admin/downloads`، `admin/identity`، `admin/owner`، `admin/sources`، `admin/submissions`، `admin/users`، `admin/tags`، `admin/publish`، `admin/auto-import`) فقط در یک ردیف عمومی یا برای محتوای کراولر آمده‌اند، نه بازبینی صفحه‌به‌صفحه.
- **عمومی:** `/tags/[slug]`، `/collections/[slug]`، `/downloads/[slug]`، `/downloads/[slug]/updates`، `/[slug]/[kind]/[id]/updates` در هیچ سندی بخش ندارند (فقط صفحهٔ مادر یا `ListingUpdates` کلی نام برده شده). `/submit` و `/bot` فقط در UI-TEXT متن‌شان آمده و در PAGES-REVIEW نیستند.
- **`/downloads/[slug]` و مسیرهای updates** اصلاً در متن دو سند نیامده‌اند (جست‌وجوی کلمهٔ `updates` در هر دو سند: صفر).

---

## ۳) لانچر Qt: چه چیزی جا مانده

کل `LauncherQt` بعد از مبنای دور اول ساخته شد (اولین کامیت `c6b594ebe`، ۲۴ دسامبر ۰۱:۴۱Z)؛ دور اول لانچر Rust را خوانده بود.

### ۳.۱ فایل‌های بی‌نام در هر سند (۱۵)

`ritro_launcher/achievements.py`، `detect.py`، `downloader.py`، `gamecfg.py`، `installer.py`، `models.py`، `netplay.py`، `overlay.py`، `paths.py`، `steam_lib.py`، `ui/context.py`، `ui/pages/detail.py`، `ui/steam_window.py`، `updater.py`، `voice.py`.
(بعضی نام‌ها مثل `library.py`، `main.py`، `social.py` هم در اسناد دیده می‌شوند ولی برای فایل‌های دیگر مثل `Launcher/src` یا نام عمومی؛ پوشش مستقیم Qt ندارند.)

### ۳.۲ متن‌های فارسی بیرون از `i18n.py`

اسکن main: **۱۲۸ خط فارسی در ۲۱ فایل بیرون از `i18n.py`**. یعنی با عوض کردن زبان به en/ru این متن‌ها فارسی می‌مانند:

| فایل | خطوط فارسی | نیم‌فاصله |
|---|---|---|
| `netplay.py` | ۳۱ | ۲ |
| `installer.py` | ۱۸ | ۳ |
| `gamecfg.py` | ۱۷ | ۱۰ |
| `downloader.py` | ۱۵ | ۰ |
| `detect.py` | ۶ | ۰ |
| `voice.py` | ۵ | ۰ |
| `steam_lib.py`، `achievements.py` | ۴ و ۳ | ۰ |
| `updater.py` | ۳ | ۳ |
| `store.py`، `api.py`، `license.py` | ۳، ۳، ۲ | ۰ |
| سایر (`smoke_test.py`، `tests/test_core.py`، `pages/detail.py`، `pages/library.py`، `library.py`، `pages/settings.py`، `pages/steam_library.py`، `steam_chrome.py`، `main_window.py`) | هرکدام ۱ | `smoke_test` ۱، `test_core` ۲ |

### ۳.۳ لانچر قدیمی Rust

`Launcher/src/*.rs` هنوز روی main است و ۸ فایلش بعد از دور اول عوض شده (`api.rs`، `covers.rs`، `friends_ui.rs`، `library.rs`، `main.rs`، `social.rs`، `steamui.rs`، `store.rs`؛ از جمله v1.0.25/26). بازبینی متن دور اول روی نسخهٔ قبلی بود و بازبینی دوم ندارد.

---

## ۴) نیم‌فاصله روی main (اسکن فعلی)

| محل | نتیجه | نکته |
|---|---|---|
| سایت `.svelte` | **۱۵۰۷ در ۶۸ فایل** | دور اول ۲۲۷۰ (سایت + لانچر Rust) شمرده بود؛ یعنی هیچ‌کدام اعمال نشده و همچنان باز است. پربیشترین: `DownloadForm` ۱۱۴، `admin/downloads` ۱۱۲، `about` ۱۰۸، `admin/identity` ۸۷، `admin/owner` ۸۵، `rules` ۸۱، `admin/auto-import` ۶۶، `ListingPage` ۶۶، `+page` ۵۲، `admin/users` ۵۰، `ModUploadPanel` ۴۷، `account` ۴۴. واژه‌ها: «می⟨z⟩شه» ۸۱، «فارسی⟨z⟩ساز» ۵۷، «جست⟨z⟩وجو» ۵۰، «می⟨z⟩کنه» ۴۸، «پیش⟨z⟩نویس» ۳۰. |
| `LauncherQt/ritro_launcher/i18n.py` | **۰** | فیکس دور ۳ سر جایش است. |
| بقیهٔ `LauncherQt` | **۲۱ در ۶ فایل** | `gamecfg` ۱۰، `installer` ۳، `updater` ۳، `netplay` ۲، `smoke_test` ۱، `tests/test_core` ۲. |
| `Launcher/src` (Rust قدیمی) | اسکن نشد | بیرون از این وظیفه. |

---

## ۵) یافته‌های تازه (فقط از بخش‌های بی‌بازبینی)

| # | فایل/قسمت | متن فعلی | پیشنهاد | دلیل | اولویت |
|---|---|---|---|---|---|
| CV1 | `admin/analytics/+page.svelte:137` | «بازدید روزبه⟨z⟩روز ({fa(report.days)} روز)» | «بازدید روز به روز» | نیم‌فاصله در تیتر نمودار (تأیید از کد) | P2 |
| CV2 | `admin/analytics` خطوط 143 و 166 | در تولتیپ «… بازدیدکنندهٔ تخمینی» ولی در سر ستون «تخمین یکتا» | یکی: «بازدیدکنندهٔ تخمینی» در هر دو | یک عدد با دو نام در یک صفحه (تأیید از کد) | P2 |
| CV3 | `admin/analytics:105` | توضیح: «فرستاده می⟨z⟩شه … شمرده نمی⟨z⟩شن» در کنار «ثبت نشده»، «ندارد» | یک لحن در کل صفحه (پیشنهاد: همان محاورهٔ سادهٔ بقیهٔ پنل و بدون ZWNJ) | لحن مخلوط در یک صفحه (تأیید از کد) | P2 |
| CV4 | `admin/github-projects/+page.svelte:135` | «ریپوهایی که کاربرا … فرستادن» | «پروژه‌هایی که کاربرا … فرستادن» | خود صفحه همه‌جا «پروژه» می‌گوید؛ «ریپو» اصطلاح لاتین‌نویسی (تأیید از کد) | P2 |
| CV5 | `admin/github-projects:164` | «کاربرا از صفحهٔ /github می⟨z⟩تونن ریپو بفرستن» | «کاربرا از صفحهٔ «پروژه‌های گیت هاب» می‌تونن پروژه بفرستن» (با لینک) | مسیر خام `/github` در جملهٔ فارسی و بی‌نقطه (تأیید از کد) | P2 |
| CV6 | `admin/github-projects:167` | «برگرد به در انتظارها» | «برگرد به «در انتظار بررسی»» | جمله نادستوری (تأیید از کد) | P2 |
| CV7 | `admin/bot-files/+page.svelte:111` | «هر فارسی⟨z⟩سازی که ربات ریت … می⟨z⟩فرسته» | «هر فارسی‌ساز که ربات ریت …» | واژه‌نامه: فارسی‌ساز = مطلب، فارسی‌سازی = فرایند؛ این‌جا خود فایل است (تأیید از کد) | P2 |
| CV8 | `admin/bot-files:119` | برچسب «اسم بازی» کنار «نام⟨z⟩های دیگر» و ستون «بازی و عنوان» | «نام بازی» | یک واژه برای یک فیلد در همان فرم (تأیید از کد) | P3 |
| CV9 | `collections/[slug]/+page.svelte:16, 31, 49` | «… آیتم تأییدشده» (سه جا) | «مطلب تأییدشده» | واژه‌نامه: در UI عمومی «مطلب»؛ PAGES-REVIEW این را برای `/collections` گفته بود ولی این زیرصفحه بازبینی نشده بود (تأیید از کد) | P2 |
| CV10 | `SteamList.svelte:22` و `HomeRow.svelte:48` | «هنوز چیزی این بخش منتشر نشده» / «هنوز چیزی این بخش نیست» | «هنوز چیزی در این بخش منتشر نشده» / «هنوز چیزی در این بخش نیست» | حرف اضافهٔ «در» جا افتاده؛ مقایسه: `EmptySearch` «هنوز چیزی این‌جا منتشر نشده» (تأیید از کد) | P3 |
| CV11 | `admin/bot-files` خطوط 107، 110، 111، 117 | عنوان/توضیح/راهنما: «فایل⟨z⟩های ربات»، «فارسی⟨z⟩سازهایی»، «این⟨z⟩جا»، «می⟨z⟩شه»، «نام⟨z⟩های» | بدون ZWNJ («فایل های ربات»، «فارسی سازهایی»، «این جا»، «می شه» …) | قاعده بدون نیم‌فاصله در صفحهٔ پنل (تأیید از کد) | P2 |
| CV12 | `admin/analytics` و `admin/github-projects` و `admin/inbox` و `/tags/[slug]` | ده‌ها ZWNJ در متن‌های دیده‌شده (بخش ۴) | بدون ZWNJ | همان قاعده؛ این صفحه‌ها در هیچ سندی ردیف ZWNJ نداشتند (تأیید از کد) | P2 |
| CV13 | `LauncherQt/ritro_launcher/gamecfg.py` ۱۰ مورد (خطوط 134، 161، 230، 238، 258، 260، 268، 275، 277، 299) | «شبیه⟨z⟩ساز استیم»، «شبیه⟨z⟩ساز بازی»، «گیت⟨z⟩هاب» | «شبیه ساز استیم»، «شبیه ساز بازی»، «گیتهاب» (واژه‌نامه: گیتهاب) | نیم‌فاصله + بیرون از `i18n.py`؛ با تغییر زبان ترجمه نمی‌شود (تأیید از کد؛ دیده شدن در توست تأییدنشده چون لانچر اجرا نشد) | P2 |
| CV14 | `LauncherQt/ritro_launcher/updater.py:95, 106, 108` | «لینک فایل نصب خالی است.»، «به⟨z⟩روزرسانی شروع شد؛ برنامه دوباره باز می‌شود.»، «فایل به⟨z⟩روزرسانی ذخیره شد: {tmp}» | بدون ZWNJ («به روزرسانی») و انتقال به `i18n.py` | متن فارسی بیرون از i18n + ZWNJ (تأیید از کد) | P2 |
| CV15 | `LauncherQt/ritro_launcher/netplay.py:130–139, 183, 186, 193, 196, 247` | ۳۱ خط فارسی وضعیت ZeroTier: «در انتظار تأیید و گرفتن IP از شبکه ZeroTier...»، «نصب خودکار ZeroTier فقط روی ویندوز انجام می⟨z⟩شود؛ ...» و «آی⟨z⟩پی همتاسه» (خط 369) | همه به کلیدهای `i18n.py`؛ «می شود»؛ «آی پی همتا» (یا «همتا») | بیرون از i18n؛ ZWNJ؛ واژهٔ ساختگی «همتاسه» (تأیید از کد) | P2 |
| CV16 | `LauncherQt/ritro_launcher/installer.py:79, 86, 122, 164, 184, 248, 252, 285, 303, 341, 353` | «فایل⟨z⟩های اصلی»، «استخراج فایل⟨z⟩ها انجام نشد.»، «پوشه استخراج⟨z⟩شده پیدا نشد.»، «لینک خارجی» … | بدون ZWNJ + انتقال به i18n؛ پیام خطا با الگوی «انجام نشد؛ دوباره امتحان کن» | بیرون از i18n؛ ZWNJ؛ خطای بی‌ادامه (تأیید از کد) | P2 |
| CV17 | `LauncherQt/ritro_launcher/downloader.py:126–402` | ۱۵ خط پیام: «فضای دیسک کافی نیست: نیاز … اما … آزاد است.»، «ابزار استخراج این فرمت پیدا نشد (7-Zip یا WinRAR نصب کن).» | به i18n؛ «… پیدا نشد؛ 7-Zip یا WinRAR نصب کن» | بیرون از i18n؛ جملهٔ رسمی + فعل امری در یک خط (تأیید از کد) | P2 |
| CV18 | `LauncherQt/ritro_launcher/voice.py:80` | «کتابخانه websockets نصب نیست؛ تماس صوتی در دسترس نیست.» | «تماس صوتی روی این سیستم در دسترس نیست» (جزئیات به لاگ) | نام بستهٔ فنی به کاربر نشان داده می‌شود؛ بیرون از i18n (تأیید از کد؛ نمایش در ویجت تأییدنشده) | P2 |
| CV19 | `steam_lib.py` (۴ خط)، `achievements.py` (۳ خط)، `detect.py` (۶ خط)، `library.py:82` | «کتابخانه استیم پیدا نشد.»، «اچیومنتی روی این سیستم پیدا نشد.»، «فایل اجرایی بازی پیدا نشد.» … | انتقال به `i18n.py` | بیرون از i18n (تأیید از کد) | P2 |

---

## ۶) تأییدنشده‌ها

- اینکه پیام‌های CV13 تا CV19 واقعاً در توست یا دیالوگ لانچر دیده می‌شوند از کد ثابت نشد چون لانچر Qt روی ویندوز اجرا نشد؛ خود رشته‌ها در کد هست.
- `netplay.py:369` («آی‌پی همتاسه») داخل `notes.append` است؛ اینکه در کدام صفحه دیده می‌شود تأییدنشده.
- رندر واقعی صفحه‌های admin در مرورگر دیده نشد؛ همه از کد است.
- متن انگلیسی `locale=en` در صفحه‌های بدون بازبینی (admin و صفحه‌های فوق) یکدست بررسی نشد.
- نقش `role` و مقادیر داده‌ای (نام بازی، عنوان اچیومنت) مثل قبل از API می‌آید و از نظر زبان چک نشد.

## ۷) پیشنهاد نوبت بعد

1. یک پاس روی `LauncherQt` بیرون از `i18n.py` (CV13–CV19): انتقال ۱۲۸ خط به `i18n.py` و حذف ۲۱ نیم‌فاصله؛ این تنها جایی است که زبان en/ru الان کامل کار نمی‌کند.
2. پاس صفحه‌های پنل بی‌بازبینی (`admin/analytics`، `bot-files`، `github-projects`، `inbox`) با همان جدول یافته‌ها (CV1–CV12).
3. اعمال فهرست نیم‌فاصلهٔ دور اول روی سایت (۱۵۰۷ مورد؛ عمدتاً `DownloadForm`، `admin/downloads`، `about`، `admin/identity`، `admin/owner`، `rules`) — این کار هنوز انجام نشده و بزرگ‌ترین دستهٔ باز است.
4. یک نگاه به لانچر Rust قدیمی اگر هنوز توزیع می‌شود (۸ فایل تغییرکرده بعد از دور اول).
