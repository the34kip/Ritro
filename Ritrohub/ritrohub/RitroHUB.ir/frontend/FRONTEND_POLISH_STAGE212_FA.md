# Ritro Stage212 — Frontend Polish

این Pass روی Frontend موجود اعمال شد و معماری SvelteKit حفظ شده است.

## تغییرات
- UI سایت به پوسته OLED مشکی/سفید با ساختار Sidebar مشابه مرجع طراحی نزدیک شد.
- Navigation دسکتاپ به Rail عمودی تبدیل شد و در موبایل به منوی بازشونده تبدیل می‌شود.
- فونت‌های Klavika و Estedad به‌عنوان تایپوگرافی اصلی حفظ و اولویت‌بندی شدند.
- کارت‌های بازی/مود، Hero، دکمه‌ها، فرم‌ها، جدول‌ها و Empty Stateها یک Design Language مشترک گرفتند.
- Hover/Focus/Selection و Skip Link برای دسترسی بهتر اضافه/یکدست شدند.
- Layout اصلی فضای Sidebar را برای محتوا لحاظ می‌کند.
- Link Preview پیش‌فرض Open Graph/Twitter برای سایت اضافه شد و از artwork موجود Ritro استفاده می‌کند.
- Account/Charm UI موجود با ساختار جدید هماهنگ می‌ماند و محدودیت ۴ Charm را در UI حفظ می‌کند.
- هیچ Route موجود حذف نشد.

## Validation
- تعداد فایل‌های Svelte: 32
- بررسی ارجاع assetها: 0 مورد مفقود
- TypeScript standalone برای `src/lib/api.ts`: موفق
- نصب dependency و `svelte-check`/`vite build`: در این محیط به دلیل timeout شبکه قابل اجرا نشد؛ بنابراین Build موفق ادعا نمی‌شود.
