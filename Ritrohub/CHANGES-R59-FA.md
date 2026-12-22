# ریلیز ۵۹ — ظاهر ریلیز ۵۳ + قابلیت های ۵۴ تا ۵۸

این بسته ظاهر ریلیز ۵۳ را که مالک تایید کرده بود برمی گرداند و قابلیت های واقعی ریلیزهای ۵۴ تا ۵۸ (بک اند، مسیرها و کامپوننت های تازه، مهاجرت ها) را روی همان ظاهر نگه می دارد.

## ۱) چرا ظاهر ۵۸ کنار گذاشته شد
ریلیز ۵۸ یک بازطراحی از صفر بود. پروتکل ظاهری اش این بود:
- app.css از ۱۴۶۷ خط به ۲۸۶ خط رسید. شمارش دقیق: ۱۷۸ کلاسی که صفحه های سایت در ریلیز ۵۳ از app.css می گرفتند (مثل admin-shell، admin-main، auth-card، catalog-list، community-page، dl-card، dl-hero، acc-item و ...) در app.css ریلیز ۵۸ وجود ندارد.
- SiteHeader، SiteFooter، Dock، SteamList، ListingPage، صفحه اصلی (/)، /downloads و +layout از نو نوشته شده بودند (SiteBackground هم از layout حذف شده بود).
- در ۱۴ صفحه دیگر (about، rules، terms، contact، feedback، guides، auth، submit، community، account/library، admin، member، mods) فقط متن ها کوتاه شده یا برچسب های تزئینی «RITRO / ...» حذف شده بود.

تصمیم ریلیز ۵۹: هر چیزی که ظاهر است از ریلیز ۵۳ دست نخورده برگشت. از ۵۴ تا ۵۸ فقط قابلیت ها نگه داشته شد، آن هم تا جایی که بدون تغییر ظاهر ۵۳ جا می شد.

## ۲) چه چیزهایی از ۵۴ تا ۵۸ نگه داشته شد

### بک اند (کل پوشه از ۵۸)
- مهاجرت های تازه: alembic/versions/0067_mod_imports.py و 0068_supporter.py. سر زنجیره الان 0068_supporter است (0066_site_visits <- 0067 <- 0068).
- API و سرویس واردکردن مود از گیم بانانا: app/api/import_mods.py، app/services/import_mods.py، app/schemas/import_mods.py، ثبت روتر در app/main.py.
- ترجمه و پایپ لاین: app/services/translate.py، app/services/gb_pipeline.py، app/services/launcher_rebrand.py، scripts/gamebanana_bridge.py.
- مدل های تازه ImportRun و ModImport در app/models/models.py و app/models/__init__.py.
- داشبورد مدیر: gamebanana_last در app/api/admin.py (خط وضعیت آخرین اجرای گیم بانانا).
- app/api/downloads.py: contributor_role در پاسخ صفحه مطلب، author_role در نظرها، role در پروفایل عمومی (همه فقط برای نقش های owner / admin / content_admin).
- .env.example: کلیدهای GEMINI_API_KEY_1 و _2 و GEMINI_MODEL و مسیرهای کش و state.
- تست ها: tests/test_gb_bridge_pure.py (۱۷ تست) و بقیه تست ها بدون تغییر نسبت به ۵۸.

### فرانت (فقط قابلیت، بدون دست زدن به ظاهر ۵۳)
- مسیر تازه /terms (صفحه شرایط استفاده).
- مسیر تازه /gatto (صفحه شرکت گاتو) و چهار تصویر برند در static/assets/brand (gatto-logo.png/webp، gatto-logotype.png/webp).
- کامپوننت تازه ModMosaic.svelte و پراپ masonry در CatalogGrid.svelte که فقط در /mods روشن است.
- کامپوننت تازه RoleStar.svelte (ستاره پیکسلی نقش) و توکن های رنگ نقش در app.css: --role-owner، --role-admin، --role-content.
- کامپوننت تازه SupportersBox.svelte (در ۵۸ هم هیچ صفحه ای از آن استفاده نمی کرد؛ بی استفاده مانده است).
- ستاره نقش در ListingPage.svelte کنار «معرفی کننده» و کنار نام نویسنده نظرها، و در صفحه /member.
- خط وضعیت گیم بانانا در /admin و نوع GamebananaLast در lib/admin/panel.svelte.ts.
- دو آدرس /terms و /gatto در sitemap.xml.

## ۳) چه چیزهایی به ریلیز ۵۳ برگشت (ظاهر)
- app.css: نسخه ۵۳ (۱۴۶۷ خط، ۳۰۶ کلاس) مبنا شد. فقط سه توکن رنگ نقش اضافه شد و باگ زوم (بخش ۴) روی آن اعمال شد. هیچ کلاسی از ۵۳ حذف نشد.
- SiteHeader.svelte، SiteFooter.svelte، Dock.svelte، SteamList.svelte، RitroBar.svelte، EmptySearch.svelte: دقیقا نسخه ۵۳ (به جز تغییر مدیا کوئری زوم).
- ListingPage.svelte: پوسته ۵۳؛ فقط سه قلاب RoleStar به آن اضافه شد.
- routes/+layout.svelte (+ بازگشت SiteBackground)، routes/+page.svelte، routes/downloads/+page.svelte: نسخه ۵۳.
- routes/about، rules، terms (تازه)، contact، feedback، guides، auth، submit، community، account/library: متن و ساختار ۵۳ (در terms، متن ۵۸ چون صفحه تازه است).
- در ریلیز ۵۸ متن چند صفحه کوتاه شده بود و برچسب های تزئینی لاتین حذف شده بود؛ همه به حال ۵۳ برگشت.
- package.json در بسته نیست؛ در ۵۸ نسخه اش 0.62.0 شده بود.

## ۴) رفع باگ زوم
مسئله: مدیا کوئری های چیدمان موبایل به شکل `@media (max-width:640px), (hover:none) and (pointer:coarse)` نوشته شده بودند. شرط اول فقط به عرض پنجره نگاه می کند، پس روی دسکتاپ هم با زوم مرورگر (که عرض موثر را زیر ۶۴۰ پیکسل می برد) چیدمان موبایل روشن می شد و صفحه به هم می ریخت.

اصلاح: شرط عرض از همه این مدیا کوئری ها برداشته شد و فقط `@media (hover:none) and (pointer:coarse)` ماند. یعنی چیدمان موبایل فقط روی صفحه های لمسی فعال می شود و دسکتاپ در هر زومی چیدمان دسکتاپ خودش را نگه می دارد.

- تعداد: ۶۱ مدیا کوئری در ۳۹ فایل (۵۹ مورد از نوع ترکیبی ۶۴۰ + pointer، و ۲ مورد که فقط ۶۴۰ بود: admin/analytics و gatto).
- فایل ها: کل app.css و کامپوننت ها و صفحه های ۵۳ که مدیا کوئری ۶۴۰ داشتند (SiteHeader، Dock، SteamList، ListingPage، RitroBar، AdStrip، EmptySearch، StartHere، CatalogGrid، ListingRow، ListingUpdates، ReportBrokenLink، DownloadForm، AdminShell، و صفحه های دانلودها، خانه، حساب، انجمن، راهنما، وبلاگ، تماس، قوانین، ارسال مطلب، برچسب ها، ربات، شرکت، admin/companies، admin/sources، admin/media، admin/analytics) به علاوه سه فایل تازه (ModMosaic، terms، gatto).
- مدیا کوئری های عرضی دیگر (مثل ۱۰۲۳، ۹۰۰، ۷۶۰، ۷۰۰، ۵۶۰) دست نخورده اند؛ آن ها نقطه شکست پاسخ گرا هستند، نه چیدمان موبایل.
- نکته: با این تغییر، پنجره دسکتاپی که خیلی باریک شود (زیر ۶۴۰ پیکسل CSS) چیدمان دسکتاپ را نگه می دارد و ممکن است هدر و ردیف ها فشرده شوند؛ این خواسته خود مالک است (دسکتاپ در هر زوم همان چیدمان خودش).

## ۵) چه چیزی اینجا تست نشد (صریح)
- فرانت اند بیلد یا رندر نشد. node_modules در بسته نیست و این محیط اینترنت و npm install ندارد. پس بررسی ظاهری و بیلد Svelte انجام نشده و باید روی سرور با npm ci && npm run build دیده شود.
- pytest نصب نیست؛ پس تست های pytest اجرا نشدند.
- SQLAlchemy نصب شده در این محیط 1.4 است و مدل های پروژه با سبک 2.0 نوشته شده اند (Mapped و mapped_column)؛ پس تست هایی که مدل را import می کنند حتی بدون pytest هم بالا نمی آیند. argon2 و psycopg هم نصب نیستند.
- بعضی تست های قدیمی پروژه (test_zip_optimizer، test_storage_keys، test_post200_completion، test_steam_catalog) به ماژول هایی اشاره می کنند که در خود بسته ۵۳ و ۵۸ هم نیستند؛ این نقص از قبل بوده و ربطی به این ریلیز ندارد.
- آنچه اجرا شد: python3 -m compileall روی app، alembic، scripts، tests و tools بدون خطا؛ و تست های unittest خالص: test_gb_bridge_pure (۱۷ تست)، test_rit_bot_pure (۵۳ تست)، test_stage19_pure (۱۵ تست)، test_github_backup (۳ تست) همه سبز.
- alembic upgrade head روی PostgreSQL واقعی و تماس با گیم بانانا و کلیدهای Gemini تست نشده است.

## ۶) چه چیزی باز است
- صفحه /terms و /gatto در این بسته وجود دارند و در sitemap هست، ولی چون ظاهر ۵۳ (فوتر و هدر) دست نخورده مانده، لینکی به آن ها در فوتر ۵۳ اضافه نشده است. اگر مالک بخواهد، اضافه کردن دو لینک در فوتر ۵۳ یک تغییر یک خطی است.
- SupportersBox.svelte در ۵۸ هم به جایی وصل نبود؛ در این بسته هم بدون استفاده است.
- داک دسکتاپ همان جای ریلیز ۵۳ است (ریل عمودی کنار). تغییر ریلیز ۵۶ (چسباندن ریل به لبه و پایین بردن دکمه ها) برنگشت.

## ۷) نصب روی سرور
۱. زیپ را روی سرور باز کن (مثل ریلیز ۵۸):
```
rm -rf /opt/ritro-new && mkdir -p /opt/ritro-new && unzip -q -o /opt/ritro-update.zip -d /opt/ritro-new
```
۲. فایل ها را روی نسخه فعلی کپی کن:
```
cd /opt/ritro1/ritrohub
cp -r /opt/ritro-new/ritrohub/RitroHUB.ir/frontend/src/. RitroHUB.ir/frontend/src/
cp -r /opt/ritro-new/ritrohub/RitroHUB.ir/frontend/static/. RitroHUB.ir/frontend/static/
cp -r /opt/ritro-new/ritrohub/Ritro_backend/R.i.s.h/app/. Ritro_backend/R.i.s.h/app/
cp -r /opt/ritro-new/ritrohub/Ritro_backend/R.i.s.h/alembic/. Ritro_backend/R.i.s.h/alembic/
```
اگر خواستی اسکریپت ها و تست ها هم باشند:
```
cp -r /opt/ritro-new/ritrohub/Ritro_backend/R.i.s.h/scripts/. Ritro_backend/R.i.s.h/scripts/
cp -r /opt/ritro-new/ritrohub/Ritro_backend/R.i.s.h/tests/. Ritro_backend/R.i.s.h/tests/
```
۳. بک اند را داخل کانتینر ببر و بالا بیاور:
```
cd Ritro_backend/R.i.s.h && docker cp app/. ritro1-api-1:/app/app/ && docker cp alembic/. ritro1-api-1:/app/alembic/ && docker restart ritro1-api-1
docker exec ritro1-api-1 alembic upgrade head
```
سر مهاجرت باید 0068_supporter شود.
۴. فرانت را بیلد کن و سرویس وب را نو کن:
```
docker run --rm -v /opt/ritro1/ritrohub/RitroHUB.ir/frontend:/app -w /app node:20-alpine sh -c "npm run build"
docker rm -f ritro1-web
docker run -d --name ritro1-web --network host --restart unless-stopped -e PORT=3010 -e HOST=127.0.0.1 -e ORIGIN=http://127.0.0.1:8010 -v /opt/ritro1/ritrohub/RitroHUB.ir/frontend:/app -w /app node:20-alpine sh -c "node build"
```
۵. چک: صفحه اصلی، /downloads، یک صفحه مطلب، /mods (موزاییک)، /terms، /gatto، فوتر و هدر (باید همان ظاهر ۵۳ باشد)، و در پنل مدیر خط وضعیت گیم بانانا.

## ۸) ساختار بسته
```
ritrohub/
  RitroHUB.ir/frontend/src
  RitroHUB.ir/frontend/static
  Ritro_backend/R.i.s.h/app
  Ritro_backend/R.i.s.h/alembic
  Ritro_backend/R.i.s.h/scripts
  Ritro_backend/R.i.s.h/tests
  Ritro_backend/R.i.s.h/tools
  Ritro_backend/R.i.s.h/alembic.ini، requirements.txt، pyproject.toml، Dockerfile، docker-compose.yml، .env.example
CHANGES-R59-FA.md
```
__pycache__ و node_modules در بسته نیست.

## ۹) لیست فایل های دست خورده نسبت به ریلیز ۵۳
- برگشته از ۵۳ (یعنی در بسته نسخه ۵۳ است): app.css، SiteHeader، SiteFooter، Dock، SteamList، RitroBar، EmptySearch، ListingPage (به جز قلاب RoleStar)، +layout، +page، downloads، about، rules، contact، feedback، guides، auth، submit، community، account/library.
- تازه یا به روز شده از ۵۸: ModMosaic.svelte، RoleStar.svelte، SupportersBox.svelte، routes/gatto/+page.svelte، routes/terms/+page.svelte، CatalogGrid.svelte، routes/mods/+page.svelte، routes/member/[public_id]/+page.svelte، routes/admin/+page.svelte، routes/sitemap.xml/+server.ts، lib/admin/panel.svelte.ts، چهار تصویر گاتو، و کل بک اند.
- تغییر زوم: ۳۹ فایل بالای فهرست در بخش ۴.
