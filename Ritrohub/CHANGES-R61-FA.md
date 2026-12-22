# ریلیز ۶۱ - بازبینی طراحی کل سایت روی پایه ۶۰

این بسته روی درخت ریلیز ۶۰ (ظاهر ریلیز ۵۳ به علاوه تغییر فونت صفحه گاتو) کار می کند. فقط فرانت تغییر کرده و بک اند دست نخورده است. کار این ریلیز یک دور کامل بازبینی طراحی و درست کردن ایرادهای واقعی بود، بدون عوض کردن ظاهر تاییدشده ریلیز ۵۳ و بدون برگرداندن استایل ریلیز ۵۸.

## ۱) ایرادهای پیدا شده

### الف) کلاس های بدون استایل
در ۸۶ فایل Svelte پروژه، ۲۳ نام کلاس در ۱۳ فایل (جمعا ۲۶ بار استفاده) در markup بودند ولی نه در استایل همان کامپوننت و نه در src/app.css هیچ قاعده ای نداشتند:

- routes/gatto/+page.svelte: gt-brand (۱ بار) - تیتر Gatto™ این کلاس را داشت ولی قاعده نداشت
- routes/company/[slug]/+page.svelte: back (۱ بار) - لینک بازگشت بدون استایل مانده بود و مثل لینک پیش فرض مرورگر دیده می شد
- routes/submit/+page.svelte: has-error (۶ بار)
- lib/components/SteamList.svelte: is-empty، list-square، scap-letter، sl-eyebrow، sl-sub، srow-act-slot (۶ نام)
- lib/components/ListingPage.svelte: dsk-downloads-box (۲ بار)، dsk-ed-eyebrow (۳ بار)، dsk-req (۱ بار)، dsk-span (۱ بار)
- routes/downloads/+page.svelte: dsk-dl-list، dsk-filters، dsk-hub-head (۳ نام)
- بقیه: CatalogGrid (dsk-cat-list)، DownloadForm (game-pick)، ListingRow (dsk-row-head)، admin/analytics (analytics-grid)، admin/users (muted-pill)، community (dsk-comm-head)، guides (hero-copy)

از این ۲۳ نام، فقط gt-brand در صفحه /gatto تازه بود و بقیه از قبل در ریلیز ۵۳ هم بی قاعده بودند.

### ب) ایمپورت ها
هیچ ایمپورت شکسته ای وجود نداشت. ۲۸ موردی که ابزار گزارش کرد همه ./$types هستند که خود SvelteKit موقع build می سازد و در بسته نیستند.

### ج) برچسب های تزئینی eyebrow لاتین
۲۱ فایل از ۸۶ فایل Svelte برچسب RITRO / ... دارند. صفحه هایی که ظاهرشان از ۵۳ برگشته این برچسب را دارند. دو صفحه تازه ریلیز ۵۸ یعنی /gatto و /terms این برچسب را نداشتند. به /terms برچسب RITRO / TERMS اضافه شد تا با about، rules و contact یکی باشد. /gatto طبق طراحی ماکت خودش دست نخورد.

### د) مدیا کوئری های موبایل
۰ مورد @media (max-width:640px) بدون pointer:coarse پیدا شد؛ اصلاح ریلیز ۵۹ سر جایش است. در کل فرانت ۱۱۸ مدیا کوئری هست که ۶۱ بلوک آن pointer:coarse است؛ بقیه max-width ها نقطه شکست عادی هستند و جزء باگ زوم نیستند.

### ه) مسیر فایل های استاتیک
هیچ مسیر شکسته ای پیدا نشد. دو مورد اولیه فقط متن راهنما بودند (نمونه /assets/... در توضیح کد و /assets/… یا https://… در فرم پنل). همه نام های آیکون پیکسلی که به صورت داینامیک ساخته می شوند هم فایل شان در static موجود است.

### و) حقایق اشتباه و متن نمونه
- /gatto در بلوک اعضای گروه، متن نمونه درباره اسم ادمین های سایت را مثل متن نهایی نشان می داد.
- توضیح متای /gatto عبارت «بات ریترو هاب بات» داشت (کلمه بات دو بار تکرار شده بود).
- در کل فرانت ۲۰۲۷ یا سال اشتباه دیگری نبود؛ سال تاسیس ۲۰۲۶ درست است.
- یک تناقض متنی بین /terms (آپلود مود برای همه آزاد است) و /about (آپلود فایل توسط کاربر نداریم) هست که تصمیمش با مالک است و محتوایش را تغییر ندادم.

### ز) فونت ها
فقط صفحه /gatto از Lalezar استفاده می کند که تغییر ریلیز ۶۰ و خواست مالک برای ماکت است؛ بقیه صفحه ها فونت نمایشی سایت var(--face-display) را دارند. یک متغیر تعریف نشده var(--display) در آواتار صفحه member/[public_id] بود که به var(--face-display) اصلاح شد.

## ۲) تغییرات این ریلیز

### گاتو
- قاعده .gt-brand به قاعده تیتر .gt-what h1 اضافه شد تا استایل تیتر Gatto™ واقعا اعمال شود.
- متن نمونه بلوک اعضای گروه حذف شد و جایش یک خط ساده آمد: «فهرست اعضای تیم هنوز منتشر نشده.» (انگلیسی: The team list has not been published yet.). نام اعضا هنوز از طرف مالک داده نشده است.
- تکرار کلمه بات در توضیح متای فارسی صفحه درست شد.

### کلاس های بدون استایل
برای هر ۲۳ نام، قاعده ای کوتاه و هماهنگ با توکن های خود سایت اضافه شد؛ چیزی به ظاهر ۵۳ اضافه یا از آن کم نشد:
- app.css: .state-pill.muted-pill برای برچسب های بی صدا و حساب تازه در پنل کاربران.
- CatalogGrid: .dsk-cat-list؛ DownloadForm: .game-pick (position:relative)؛ ListingRow: .dsk-row-head (min-width:0).
- ListingPage: .dsk-downloads-box، .dsk-req (min-width:0)، .dsk-ed-eyebrow (flex:none)، .dsk-span (grid-column:1/-1).
- SteamList: .sl-eyebrow، .sl-sub، .scap-letter، .srow-rating.is-empty، .srow-act-slot، .steamlist.list-square.
- downloads: .dsk-hub-head، .dsk-filters، .dsk-dl-list؛ community: .dsk-comm-head؛ guides: .hero-copy (min-width:0).
- submit: رنگ لیبل فیلدهای خطادار با .field.has-error.
- admin/analytics: .analytics-grid (min-width:0).
- company/[slug]: استایل .back مثل صفحه کتابخانه و صفحه تغییرات (display inline-flex، رنگ w-56، فاصله ۶ پیکسل و حاشیه پایین ۱۴ پیکسل).

### همراستا کردن جزئیات بین صفحه ها
- /mods: کارت های ModMosaic حالا مثل بقیه کارت های سایت خط مویی ۱ پیکسلی و پس زمینه w-05 با نویز دارند (کامنت خود کامپوننت هم از اول همین را می گفت ولی border:0 بود)؛ فاصله دو ستون روی موبایل از ۱۰ به ۱۴ پیکسل رسید تا با فاصله کارت های SteamList یکی باشد.
- /company: لینک بازگشت دیگر لینک خام مرورگر نیست.
- /terms: برچسب RITRO / TERMS اضافه شد و استایل های بی استفاده همان صفحه (.terms-head .lead و .terms-links) حذف شد.
- /member: فونت آواتار اصلاح شد.
- /submit: لیبل فیلد خطادار با رنگ متن اصلی پررنگ تر می شود.
- /admin/users: کلاس muted-pill قاعده گرفت.

### استایل های مرده حذف شده
- .empty-art در ListingUpdates، account/library و tags/[slug]
- .feed-empty-art در routes/+page.svelte
- .terms-head .lead و .terms-links در terms
- .mm-star در ModMosaic

## ۳) چه چیزی تغییر نکرد و چرا
- نام اعضای تیم /gatto: هنوز از طرف مالک داده نشده؛ یک خط «هنوز منتشر نشده» گذاشته شد.
- تناقض متن /terms و /about درباره آپلود کاربر: این یک تصمیم محتوایی و حقوقی است و بدون نظر مالک تغییر متن قانونی را درست نمی دانم.
- فونت ها و برچسب های ۵۳ (از جمله استفاده صفحه هایی مثل tags، library و weblog از پشته Ritro Klavika,Ritro Estedad به جای Sorena) دست نخورد چون بخشی از ظاهر تاییدشده ۵۳ است.
- ۲۷ کلاس بی استفاده تاریخی در app.css (مثل account-link، admin-toolbar، sl-row، sl-thumb) را دست نزدم چون app.css مرجع ظاهر ۵۳ است و ممکن است در پنل یا کد قدیمی هنوز استفاده شوند.
- SupportersBox.svelte همچنان بدون استفاده است (از ۵۸ به این طرف به هیچ صفحه ای وصل نبود).
- لینک /gatto و /terms در فوتر اضافه نشد؛ فوتر عمدا همان فوتر ۵۳ مانده است.
- بک اند هیچ تغییری ندارد.

## ۴) فایل های تغییریافته
- RitroHUB.ir/frontend/src/app.css
- RitroHUB.ir/frontend/src/lib/components/CatalogGrid.svelte
- RitroHUB.ir/frontend/src/lib/components/DownloadForm.svelte
- RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte
- RitroHUB.ir/frontend/src/lib/components/ListingRow.svelte
- RitroHUB.ir/frontend/src/lib/components/ListingUpdates.svelte
- RitroHUB.ir/frontend/src/lib/components/ModMosaic.svelte
- RitroHUB.ir/frontend/src/lib/components/SteamList.svelte
- RitroHUB.ir/frontend/src/routes/+page.svelte
- RitroHUB.ir/frontend/src/routes/account/library/+page.svelte
- RitroHUB.ir/frontend/src/routes/admin/analytics/+page.svelte
- RitroHUB.ir/frontend/src/routes/community/+page.svelte
- RitroHUB.ir/frontend/src/routes/company/[slug]/+page.svelte
- RitroHUB.ir/frontend/src/routes/downloads/+page.svelte
- RitroHUB.ir/frontend/src/routes/gatto/+page.svelte
- RitroHUB.ir/frontend/src/routes/guides/+page.svelte
- RitroHUB.ir/frontend/src/routes/member/[public_id]/+page.svelte
- RitroHUB.ir/frontend/src/routes/submit/+page.svelte
- RitroHUB.ir/frontend/src/routes/tags/[slug]/+page.svelte
- RitroHUB.ir/frontend/src/routes/terms/+page.svelte

## ۵) بررسی های انجام شده
- ممیزی کلاس ها: قبل ۲۳ نام در ۱۳ فایل، بعد ۰ مورد.
- بررسی ایمپورت ها: ۰ ایمپورت واقعی گم شده (فقط ۲۸ مورد $types تولیدی).
- بررسی مسیر فایل های استاتیک: ۰ مسیر شکسته (با احتساب آیکون های پیکسلی داینامیک).
- مدیا کوئری max-width:640px بدون pointer:coarse: ۰ مورد.
- بررسی تعادل تگ ها و آکولادها در همه ۸۶ فایل Svelte: ۰ ایراد.
- python3 -m compileall روی app، alembic، scripts، tests و tools بک اند بدون خطا؛ فایل های بک اند تغییری ندارند و فایل های pyc در بسته نیست.
- npm run build و رندر واقعی انجام نشد چون node_modules و اینترنت در این محیط نیست؛ باید روی سرور با npm ci و npm run build دیده شود.
- تست های pytest اجرا نشدند (pytest در این محیط نصب نیست).

## ۶) نصب روی سرور
زیپ را باز کن و فقط فرانت را روی نسخه فعلی کپی کن (بک اند عوض نشده):
```
rm -rf /opt/ritro-new && mkdir -p /opt/ritro-new && unzip -q -o /opt/ritro-update.zip -d /opt/ritro-new
cd /opt/ritro1/ritrohub
cp -r /opt/ritro-new/ritrohub/RitroHUB.ir/frontend/src/. RitroHUB.ir/frontend/src/
cp -r /opt/ritro-new/ritrohub/RitroHUB.ir/frontend/static/. RitroHUB.ir/frontend/static/
```
بعد فرانت را مثل قبل build و ریستارت کن.
