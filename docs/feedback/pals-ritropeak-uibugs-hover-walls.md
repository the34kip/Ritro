# بازبینی باگ های واقعی UI/UX - لایه دکمه ها و کارت ها در هاور، و دیوارها و پس زمینه

تاریخ: 2026-12-24 (تهران) - Pally (the34kip)
مبنا: main در کامیت `49bede3eeec9d1b8971404ccf1c92f65be0b3404` (24 Dec 2026, 18:52Z). فقط خواندن کد؛ هیچ کدی تغییر نکرد.
همه مسیرها زیر `Ritrohub/ritrohub/RitroHUB.ir/frontend/src` هستند.

## روش

- CSS سراسری کامل خوانده شد: `app.css`، `ritro-design-system-r1.css`، `glass-dusk.css` و `glass-dusk-2` تا `glass-dusk-6`، `site108-hover.css`.
- کامپوننت ها و صفحه ها: `SiteBackground`، `SiteHeader`، `Dock`، `SiteFooter`، `ToTop`، `SteamRow`، `SteamCard`، `SteamList`، `StoreCarousel`، `StoreBoxShelf`، `StoreWideGrid`، `StoreBigRow`، `StoreCategoryRow`، `StoreWideTile`، `PortraitTile`، `ListRow`، `HomeRow`، `TopPicks`، `CoverCollage`، `GlassHub`، `DirectoryView`، `SaveButton`، `StarRating`، `DownloadSoon`، `RecentViews`، `ListingPage`، `DownloadForm`؛ مسیرهای `+layout.svelte`، `+layout.server.ts`، `+page.svelte`، `api.ts`، `app.html`.
- «تاییدشده از کد» یعنی نتیجه از خود قواعد، ترتیب لایه ها و ویژگی سلکتورها قطعی است. «تاییدنشده» یعنی برای قطعیت باید در مرورگر یا دستگاه واقعی دیده شود.
- ارجاع به CSS با نام فایل و خود انتخابگر (selector) آمده تا با یک grep یکجا پیدا شود؛ شماره خط برای `ListingPage.svelte` آمده که فایلش کامل در دسترس بود.
- موردهای کلمه و نیم فاصله و موردهایی که در گزارش های قبل آمده حذف شدند؛ یادآوری موردهای باز فقط یک جا و با ذکر منبع.

## خلاصه

- P0: نداریم.
- P1: ۱ مورد (۱).
- P2: ۱۳ مورد (۲ تا ۱۴)، که مورد ۱۳ یادآوری مورد باز قبلی است.

---

## P1

### ۱) فلش های قبلی/بعدی ردیف های افقی می روند زیر کارت هاورشده و کلیک نمی خورند
- صفحه: خانه (همه ردیف های افقی `SteamRow`)، «اخیرا دیدی»
- فایل و قاعده: `lib/components/SteamRow.svelte` (در `<style>` همان کامپوننت): `.srow-stage > .srow-arrow{...z-index:6}` و `.srow-track{overflow-x:auto;overflow-y:hidden}`؛ قرارداد هاور در `ritro-design-system-r1.css` بخش Interaction contract: `.site-shell article.scard[class]:hover{transform:...;position:relative;z-index:8}` (و همان در `glass-dusk-6.css`: `.site-shell .scard:hover{position:relative;z-index:8}`)
- چه چیزی دیده می شود: روی دسکتاپ، موس که از روی کارت های ردیف به سمت فلش لبه می آید، کارت هاور می شود، ۱.۰۴۵ برابر و ۱.۲ درجه می چرخد و با `z-index:8` روی فلش (`z-index:6`) می نشیند. فلش زیر کارت گم می شود و کلیک روی همان نقطه به جای اسکرول ردیف، صفحهٔ مطلب را باز می کند. برای برگشتن به فلش باید موس را از ردیف بیرون ببرد.
- چرا باگ است: `.srow-stage` فقط `position:relative` دارد و `z-index` ندارد، پس نه خودش و نه `.srow-track` (فقط scroll container است) زمینهٔ لایه بندی نمی سازند؛ هم فلش و هم کارت ها در زمینهٔ لایه بندی `main` (که به عنوان flex item با `z-index:1` ساخته شده) رده بندی می شوند. عدد ۸ کارت از ۶ فلش بیشتر است و کارت بالا می آید. شاهد کنترلی: در `glass-dusk-6.css` فلش کاروسل دیگر `.sstore-arrow` هم `z-index:8` دارد، ولی چون در DOM بعد از `.sfeat-grid` می آید، در تساوی ۸ بالای کارت ها می ماند؛ در `SteamRow` این برابری وجود ندارد.
- فلش `inset-inline-start:0` با عرض ۳۴px روی کارت اول (که از padding-inline 6px شروع می شود) می نشیند، پس دقیقا همان ناحیه درگیر است.
- شدت: P1 (کنترل اصلی ردیف های صفحهٔ اصلی روی دسکتاپ از کار می افتد)
- وضعیت: تاییدشده از کد

---

## P2

### ۲) لبهٔ پایین کارت هاورشده در ردیف های «مرتبط ها» و «اگه اینو دوست داشتی» بریده می شود
- صفحه: `/[slug]/[Kind]/[id]`
- فایل و قاعده: `glass-dusk-2.css`: `.site-shell .dl-page .related-track{padding-bottom:4px}` در برابر `site108-hover.css`: `.site-shell .srow-track, .site-shell .tile-track, .site-shell .related-track, .site-shell .scat-track{padding-block:10px;margin-block:-10px;padding-inline:6px;margin-inline:-6px}`؛ بریدن از `glass-dusk-5.css`: `.site-shell .srow-track, .site-shell .tile-track, .site-shell .related-track{overflow-y:hidden}`؛ `glass-dusk-2.css`: `.site-shell .dl-page .related-track > *{flex:0 0 clamp(118px,13vw,156px)}`
- چه چیزی دیده می شود: کارت های ۲:۳ این دو ردیف (که هر دو `tile-track related-track` هستند و `PortraitTile` دارند) وقتی هاور می شوند بزرگ و کج می شوند، ولی پایینشان چند پیکسل بریده است؛ لبهٔ پایین کادر جعبهٔ کارت صاف می شود و جای بیرون زدگی چرخش دیده نمی شود.
- چرا باگ است: سلکتور `glass-dusk-2.css` سه کلاس دارد (0,3,0) و از `.site-shell .related-track` در `site108-hover.css` (0,2,0) قوی تر است، هرچند فایلش قبل تر می آید؛ پس `padding-bottom` روی ۴px می ماند و فقط `padding-top` ده پیکسل است. `margin-block:-10px` هم که از `site108-hover.css` می ماند جعبه را ۱۰px بالا/پایین می کشد. بیرون زدگی یک کارت ۱۵۶px با ارتفاع حدود ۲۹۰px (تصویر ۲:۳ + بدنه) هنگام هاور حدود ۰.۰۲۲۵×۲۹۰ + ۰.۰۲۰۹×۷۸ ≈ ۸ پیکسل از هر طرف است؛ یعنی حدود ۴px پایین بریده می شود.
- همین موضوع در `.srow-track` (`SteamRow.svelte`) هم احتمالا هست: قاعدهٔ scoped همان کامپوننت `padding-bottom:var(--s2)` (۸px) دارد که با `padding-block:10px` تساوی ویژگی دارد و اگر CSS کامپوننت بعد از CSS سراسری بیاید، ۸px می ماند و بیرون زدگی حدود ۹px حدود ۱px بریده می شود. این یکی وابسته به ترتیب CSS نهایی است.
- شدت: P2 (فقط ظاهر هاور)
- وضعیت: تاییدشده از کد برای `related-track`؛ برای `srow-track` تاییدنشده (وابسته به ترتیب CSS)

### ۳) در صفحه های با «ظاهر خاص» نوار sticky دانلود در موبایل دیگر sticky نیست
- صفحه: `/[slug]/[Kind]/[id]` با `pro_appearance.background_image`
- فایل: `lib/components/ListingPage.svelte` خط 1644: `.dl-page.has-pro-look > :not(.pro-page-bg){position:relative;z-index:1}`؛ خطوط 2085 و 2138: `.dl-pin{position:sticky;bottom:calc(88px + env(safe-area-inset-bottom,0px));z-index:30}`
- چه چیزی دیده می شود: در موبایل، روی صفحه های معمولی نوار «دانلود» پایین صفحه می چسبد؛ روی صفحه ای که ظاهر خاص دارد همان نوار با محتوا اسکرول می شود و دیگر همراه شما نمی آید.
- چرا: ویژگی سلکتور `position:relative` (سه کلاس، 0,3,0) از `.dl-pin` با کلاس scoped (0,2,0) بیشتر است و `position` را روی همهٔ فرزندان مستقیم `dl-page` از جمله `.dl-pin` بازنویسی می کند.
- شدت: P2 (فقط صفحه های Pro روی لمسی)
- وضعیت: تاییدشده از کد

### ۴) پس زمینهٔ «ظاهر خاص» فقط داخل ستون ۱۲۴۰px است و دیوار خود سایت را در همان ستون می پوشاند
- صفحه: `/[slug]/[Kind]/[id]` با ظاهر خاص
- فایل: `lib/components/ListingPage.svelte` خطوط 1638-1643: `.dl-page{position:relative}`، `.dl-page.has-pro-look{background-color:var(--paper)}`، `.pro-page-bg{position:absolute;inset:0;z-index:0;...background:var(--paper)}`، `.pro-page-bg img{...object-fit:cover;opacity:.55}`؛ و `.dl-page{max-width:var(--content)}` (همان فایل)
- چه چیزی دیده می شود: تصویر زمینه فقط به اندازهٔ ستون محتوا (حداکثر ۱۲۴۰px) و به بلندی همان بخش کشیده می شود؛ بیرون ستون در نمایشگر عریض، بالای هدر و پایین فوتر همان دیوار سایت دیده می شود. در همان ستون هم `background-color:var(--paper)` پس زمینهٔ کاشی سایت را قطع می کند. یعنی به جای دیوار صفحه، یک قاب عکس عمودی وسط صفحه است.
- چرا: `position:absolute` نسبت به `.dl-page` (نه `body` یا `.site-shell`) اندازه گرفته می شود و آن المان `max-width` دارد و padding دارد.
- شدت: P2
- وضعیت: تاییدشده از کد (اثر بصری در نمایشگر عریض تاییدنشده)

### ۵) اگر آدرس پس زمینه دقیقا برابر کاشی پیش فرض با `?v=7` نباشد، کاشی تکرار نمی شود و به یک عکس کشیدهٔ تمام صفحه تبدیل می شود
- صفحه: همهٔ صفحات عمومی (کامپوننت سراسری)
- فایل: `lib/components/SiteBackground.svelte`: `imageSrc` و شاخهٔ `{#if imageSrc && imageSrc === DEFAULT_BACKGROUND_IMAGE}` که `div.site-bg-tile` را می سازد؛ در غیر این صورت `<img class="site-bg-layer site-bg-img">`؛ `lib/api.ts`: `DEFAULT_BACKGROUND_IMAGE = '/assets/brand/bg-tile.jpg?v=7'`؛ `app.css`: `.site-bg-img{object-fit:cover;object-position:center}`
- چه چیزی دیده می شود: اگر `appearance.background_image` همان فایل کاشی را بدون query ذخیره کرده باشد (مثلا از گالری پنل انتخاب شده یا از نسخهٔ قبلی `?v=6` مانده)، کل صفحه یک بار با همان تصویر کشیده دیده می شود به جای تکرار ۱۲۸px؛ یعنی دیوار محو و بزرگ می شود.
- این همان مورد T4 گزارش دور سوم است، اینجا از سمت خود سایت: مقایسه رشته ای دقیق، هر مقداری جز همان رشته را به شاخهٔ `img` می فرستد.
- شدت: P2
- وضعیت: تاییدشده از کد؛ اینکه پنل چه مقداری ذخیره می کند تاییدنشده

### ۶) body هنوز خودش کاشی ۱۲۸px را با شفافیت کامل دارد، زیر پوستهٔ مشکی سایت
- صفحه: همهٔ صفحات
- فایل: `app.css`: `body{margin:0;min-width:320px;background:#0b0b0b url('/assets/brand/bg-tile.jpg?v=7') repeat;background-size:128px 128px;...}` و `.site-shell{...background:var(--paper)}` (`#000`)، `.bare-shell{...background:var(--paper)}`
- چه چیزی دیده می شود: پوستهٔ سایت کاملا مشکی و پوشاننده است، پس کاشی body تقریبا هیچ جا دیده نمی شود؛ ولی در کشیده شدن کشسان صفحه در iOS/اندروید (overscroll) همان کاشی با شدت ۱۰۰٪ از پشت پوسته بیرون می زند و با لایهٔ ثابت ۴۰٪ سایت که آن لحظه ساکن است دو دیوار مختلف روی هم دیده می شود. اگر مالک پیش ست «مشکی عادی» بگذارد، سایت باید بی نقش باشد ولی در همان لحظه باز کاشی دیده می شود.
- هزینه: همان فایل کاشی یک بار اضافه هم دانلود و رنگ آمیزی می شود.
- شدت: P2
- وضعیت: تاییدشده از کد؛ دیده شدن در overscroll تاییدنشده (نیاز به دستگاه واقعی)

### ۷) پیش ست «نویز پیکسلی» در خروجی سرور خالی است و بعد از اجرای اسکریپت ظاهر می شود
- فایل: `lib/components/SiteBackground.svelte`: `{#else if cleanPreset === 'noise' && noiseTile}` و `$effect` که `noiseTile` را فقط در مرورگر می سازد
- چه چیزی دیده می شود: با انتخاب این پیش ست، HTML اول (SSR) هیچ لایه ای ندارد؛ صفحه اول با زمینهٔ مشکی خالی می آید و بعد از hydration نویز یک باره می پرد. اگر اسکریپت نرسد، صفحه بی نقش می ماند.
- نکتهٔ کنارش: `bgSeed` در `routes/+layout.server.ts` هر درخواست تازه است، پس کلید کش `sessionStorage` هم هر بار تازه است و کش عملا فقط برای ناوبری داخل سایت به کار می آید.
- شدت: P2
- وضعیت: تاییدشده از کد

### ۸) ردیف های فهرست در هاور هیچ تغییر رنگ زمینه ندارند
- صفحه: `/downloads`، `/tags/<slug>`، کتابخانه
- فایل: `app.css`: `.lrow:hover{background:var(--surface-3)}` (0,2,0)؛ `glass-dusk.css`: `.site-shell .card, .site-shell .simple-card, .site-shell .notice, .site-shell .lrow, .site-shell .block{background:var(--surface-2);border:1px solid var(--gd-line)}` (0,2,0 ولی بعد تر)؛ `glass-dusk-5.css`: `.site-shell .list-grid .lrow{...background:var(--surface-2)}` (0,3,0)
- چه چیزی دیده می شود: روی دسکتاپ موس که روی یک ردیف فهرست می رود فقط کارت کمی بزرگ و کج می شود؛ رنگ زمینه #121212 نمی شود. در موبایل `site108-hover.css` صریحا `.site-shell .lrow[class]:hover{background:var(--surface-2)}` را برمی گرداند، یعنی حالت هاور از قبل در نظر گرفته شده بود ولی روی دسکتاپ با ویژگی سلکتور از کار افتاده است.
- شدت: P2
- وضعیت: تاییدشده از کد

### ۹) بردکرامب صفحهٔ مطلب در هاور ضخیم می شود و بقیهٔ خط را جابه جا می کند
- فایل: `lib/components/ListingPage.svelte` خط 1672: `.crumb a:hover{color:var(--ink);font-weight:700}`
- چه چیزی دیده می شود: موس که روی «خانه» یا «دانلودها» در مسیر بالای مطلب می رود، متن ضخیم می شود، عرضش بیشتر می شود و جداکننده ها و ادامهٔ مسیر کنار می روند؛ با بیرون رفتن موس برمی گردند. یعنی هاور روی خودش یک لرزش چیدمان است.
- شدت: P2
- وضعیت: تاییدشده از کد

### ۱۰) چیپ شرکت بدون لوگو حرف اول سفید روی مربع سفید دارد
- صفحه: `/downloads` (فیلترها، ردیف شرکت ها)
- فایل: `lib/components/DirectoryView.svelte` (در `<style>`): `.chip-letter{...background:var(--bone);color:var(--ink);...}`؛ `app.css`: `--bone:#fff` و `--ink:#fff`
- چه چیزی دیده می شود: در ردیف «شرکت ها»، چیپ شرکتی که لوگو ندارد به جای حرف اول فقط یک مربع سفید خالی نشان می دهد (متن هم سفید است).
- شدت: P2
- وضعیت: تاییدشده از کد

### ۱۱) دکمهٔ «برگرد بالا» در موبایل چند پیکسل زیر داک می رود
- فایل: `glass-dusk-2.css` بخش `@media (hover:none) and (pointer:coarse)`: `.site-shell > .to-top{bottom:calc(76px + env(safe-area-inset-bottom,0px))}`؛ `app.css`: `.site-shell > .to-top{z-index:40}` و `.site-shell > .dock{z-index:60}`؛ `ritro-design-system-r1.css` بخش موبایل: `--dock-h:68px` و `.site-shell > .dock{bottom:calc(var(--dock-gap) + env(safe-area-inset-bottom,0px))}` با `--dock-gap:12px`
- چه چیزی دیده می شود: لبهٔ بالایی داک موبایل ۱۲+۶۸=۸۰px از پایین است؛ دکمه از ۷۶px شروع می شود (ارتفاع ۴۴px)، پس ۴px پایینش پشت داک (z-index بالاتر) پنهان می شود.
- شدت: P2 (چند پیکسل)
- وضعیت: تاییدشده از کد (محاسبه از توکن ها)

### ۱۲) `will-change: transform` روی همهٔ کارت های صفحه دسکتاپ می نشیند
- فایل: `ritro-design-system-r1.css` بخش Interaction contract: برای ۹ نوع کارت (`article.scard`، `article.ptile`، `article.lrow`، `.gd-cover-card`، `.swt`، `.store-kind-tile`، `.sfeat-card`، `.scat-tile`، `.collection-card`) `will-change: transform` می گذارد، بی قید به هاور بودن
- چه چیزی دیده می شود: صفحهٔ اصلی حدود ۱۵۰ تا ۱۸۰ کارت دارد (ردیف ها، کاروسل ۹تایی، گرید ۸تایی، ۴۰ ردیف چارت، دسته بندی ها، ردیف های بزرگ، مجموعه ها). هر کدام یک لایهٔ گرافیکی جدا می شود؛ روی لپ تاپ های ضعیف و گرافیک یکپارچه این تعداد لایه هم حافظه می برد و هم اسکرول را کند می کند.
- شدت: P2
- وضعیت: تاییدنشده (اثر واقعی نیاز به اندازه گیری روی دستگاه دارد؛ تعداد کارت ها از کد صفحهٔ اصلی شمرده شد)

### ۱۳) لبهٔ راست کاشی، نوار روشن (یادآوری مورد باز)
- همان مورد T2 گزارش `docs/feedback/pals-ritropeak-round3.md` است و هنوز باز است: خود `static/assets/brand/bg-tile.jpg` (۵۱۲×۵۱۲) در لبهٔ راست باند روشن دارد؛ با تکرار ۱۲۸px یک ستون روشن هر 128px دیده می شود. این بار از سمت لایه ها بررسی شد و مشکل از CSS نیست: `background-position:0 0` و `background-size:128px 128px` درست است و ۵۱۲ بر ۱۲۸ بخش پذیر است؛ خود تصویر درز دارد.
- شدت: P1 (طبق گزارش قبلی)
- وضعیت: تاییدشده در گزارش قبلی؛ اینجا فقط لایه ها تایید شد

### ۱۴) پنل هاور کارت های `sfeat` در لمسی هیچ وقت باز نمی شود (تصمیم، نه باگ)
- فایل: `glass-dusk-6.css`: `.sfeat-panel{opacity:0;visibility:hidden;pointer-events:none}` و باز شدنش فقط داخل `@media (hover: hover)`؛ `site108-hover.css`: در `@media (hover:none), (pointer:coarse)` دوباره با `!important` پنهان می شود.
- چه چیزی دیده می شود: در موبایل کارت ها فقط عنوان و نوع و حجم را نشان می دهند (`.sfeat-base`) و امتیاز، برچسب ها و دکمهٔ پنل هیچ وقت دیده نمی شوند؛ کل کارت آدم را به صفحهٔ مطلب می برد.
- شدت: P2 (اطلاعات و دکمهٔ پنل در موبایل دیده نمی شود، ولی راه اصلی بسته نیست)
- وضعیت: تاییدشده از کد

---

## بررسی شد و مشکلی نبود

- برعکس شدن جهت چرخش در RTL: سلکتور `[dir="rtl"] .site-shell article.scard[class]:hover` در `site108-hover.css` واقعا می گیرد، چون `app.html` روی `<html>` هم `dir="rtl"` گذاشته (نه فقط روی `.site-shell`).
- لایه بندی دیوار: `.site-bg` با `z-index:0` و `pointer-events:none` و `aria-hidden` است و `main` و بقیه فرزندان `.site-shell` به عنوان flex item با `z-index:1` بالای آن می نشینند؛ هدر ۵۰، داک ۶۰، to-top ۴۰، skip-link ۱۰۰ و `DownloadSoon` با `z-index:200` ترتیب درستی دارند.
- اگر تصویر پس زمینهٔ آپلودی لود نشود، `onerror` خودش `display:none` می کند و صفحه به مشکی برمی گردد.
- در لمسی همهٔ تبدیل های هاور با `!important` خاموش شده اند (`site108-hover.css`) و حالت هاور گیر نمی کند.
- فلش های `.sstore-arrow` (کاروسل و قفسه) با اینکه هم `z-index:8` هستند، چون در DOM بعد از کارت ها می آیند بالای کارت هاورشده می مانند؛ مشکل مورد ۱ فقط مال `.srow-arrow` است.
- تصویرها داخل کارت ها در هاور هیچ تبدیل یا فیلتری نمی گیرند و `scale:none !important` هم دارند؛ هاور کارت فقط روی خود کارت است.

## بررسی نشد

- مرورگر واقعی در این اجرا نبود؛ هیچ موردی با کلیک واقعی تست نشد. اعداد برش (مورد ۲) و لبه ها (مورد ۱۱) از روی توکن ها و نسبت مقیاس ۱.۰۴۵ و چرخش ۱.۲ درجه حساب شده اند، نه از اسکرین شات.
- overscroll روی iOS و اندروید (مورد ۶) و رفتار لایهٔ ثابت روی موبایل دیده نشد.
- پنل ادمین و صفحه های گروه/حساب فقط سطحی نگاه شدند؛ بازبینی همهٔ لایه ها و پاپ اپ های آن انجام نشد.
- صفحهٔ `/account` با موبایل واقعی تست نشد.

## پیشنهاد ترتیب کار

۱. فلش ردیف (مورد ۱): یک `z-index` بالاتر از ۸ برای `.srow-arrow` یا `z-index:9` در قاعده هاور کارت، کار را درست می کند.
۲. بریدن ردیف مرتبط ها (مورد ۲): `padding-bottom` را با همان ویژگی در `site108-hover.css` روی ۱۰px بگذار یا قاعدهٔ `glass-dusk-2.css` را بردار.
۳. ظاهر خاص (مورد ۳ و ۴): `position:relative` را از همهٔ فرزندان `dl-page` بردار یا `.dl-pin` را مستثنی کن.
۴. بقیه P2 ها تک تک و کم خطرند؛ مورد ۱۳ (درز کاشی) همان فیکس تصویر در گزارش دور ۳ است.
