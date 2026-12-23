# ممیزی R1 - بخش دوم: فولدر، دکمه ذخیره، نشان نوع + کارهای اعمال شده

تاریخ: 2026-12-23 - محدوده: مارک آپ کامپوننت های سایت بیرون از فایل های استایل سراسری (طبق تقسیم 12:47)

## فایل های خوانده شده در این بخش

- `src/lib/components/SiteFooter.svelte`
- `src/lib/components/SaveButton.svelte`
- `src/lib/components/KindWord.svelte`

## یافته ها

### SiteFooter.svelte
- چند متن فارسی در حالت locale=en هم فارسی مانده بود: aria-label برند، متن کپی‌رایت، دو خط حقوقی، عنوان و توضیح بخش منابع، متن خالی منابع، title منبع بدون لینک.
- `style="image-rendering:pixelated"` روی آیکون های بله و ربات تکراری بود؛ استایل سراسری `.ft-social img` همین کار را می کند.
- لینک خارجی لانچر به `Ritro-launcher-v2/releases/latest/download/RitroLauncher-Setup.exe` اشاره دارد (فقط لینک است، تغییر داده نشد).
- ساختار کلاس ها (.ft-groups، .ft-brandrow، .footer-sources، .sources-list و ...) دست نخورد.

### SaveButton.svelte
- آیکون جایگزین bookmark با کلاس `px-icon` بود و `style="image-rendering:pixelated"` inline هم داشت (تکراری).
- منطق mask روی `currentColor`، `aria-pressed`، حالت `pill` و `disabled` سالم است.

### KindWord.svelte
- تصویرهای کلمه پیکسلی برای پنج نوع (بازی، مود، فارسی ساز، ابزار، پیشنهادی) با alt برابر متن و fallback متنی؛ مشکلی دیده نشد.

## کارهای مارک آپ که این دور اعمال شد (کامیت های برگشت پذیر)

- `575ce3b` SiteHeader: aria-label برند بر اساس locale؛ حذف استایل inline پیکسلی از آیکون جستجو.
- `4a193ea` Dock: اسکرول به فوکوس جستجو در حالت prefers-reduced-motion به صورت خودکار (بدون smooth).
- `abe8b8d` ListRow: توضیح بالای فایل با کاور 2:3 هم راست شد؛ حذف استایل inline پیکسلی از دو آیکون دانلود.
- `a8aaac7` و اصلاحیه `8f4b5bd` PortraitTile: توضیح بالای فایل درست شد (امتیاز زیر کاور)؛ خط `const url` در hoverStart در کامیت اول جا افتاده بود و در اصلاحیه برگشت.
- `385144c` SiteFooter: متن ها و aria-label ها بر اساس locale؛ حذف استایل inline پیکسلی بله و ربات.
- `f56d511` SaveButton: حذف استایل inline پیکسلی از آیکون جایگزین.

نکته: هیچ کدام از فایل های app.css، glass-dusk*.css و +layout.svelte تغییر نکرد و هیچ نام کلاس یا هوک CSS عوض نشد.

## باقی مانده برای ادامه R1

- `ListingPage.svelte` (124 کیلوبایت)، `DownloadForm.svelte` (85 کیلوبایت)، `ModUploadPanel.svelte` (44 کیلوبایت)، `DirectoryView.svelte`، کامپوننت های Steam* و Store*، `Seo.svelte`، `SiteBackground.svelte`، `StarRating.svelte`، `Switch.svelte` و صفحه های زیر `src/routes`.
- اصلاح های بعدی در محدوده: رشته های باقی مانده hard-coded فارسی در حالت en، حذف استایل inline پیکسلی در دیگر کامپوننت ها (فقط جایی که کلاس px-icon یا استایل سراسری مطمئن باشد)، و بازبینی کاراکترهای دوطرفه.
- هیچ build یا svelte-check اجرا نشد (در این محیط ابزار build در دسترس نیست)؛ باید بعد از تحویل به سرور اجرا شود.
