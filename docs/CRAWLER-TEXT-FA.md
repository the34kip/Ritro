# متن های انگلیسی کراولر استیم — ترجمه و بازبینی

تاریخ: 2026-12-23 (تهران) — ritropeak (محدوده: ترجمه و بازبینی متن های انگلیسی کراولر استیم و مراحل review)

این سند فهرست همه متن ها و برچسب های انگلیسی ای است که از مسیر کراولر استیم به توضیحات، صفحه یا مراحل بازبینی سایت می رسند، همراه با ترجمه فارسی و نکته های بازبینی.

## خلاصه یافته ها

- کراولر استیم در `app/api/steam_crawler.py` (تابع `_create_draft_from_steam`) از `app/services/steam_import.py` (`lookup`) و `app/services/steam_sync.py` (`fetch_profile` و `_fetch_review_summary`) و `app/services/steam_crawl.py` (جست وجو در سایت های ایرانی) استفاده می کند. کراول خودکار بازی ها در `app/services/auto_import.py` و `app/api/auto_import.py` هم از همان خط لوله می سازد.
- استیم با `l=english` و `cc=us` خوانده می شود. بنابراین عنوان بازی (اسم خاص)، خلاصه (`short_description`)، توضیح و بدنه (`about_the_game`)، نیازمندی های سیستم، ژانرها، دسته بندی ها، تاریخ انتشار و برچسب نظرهای استیم انگلیسی اند.
- در مسیر کراولر هیچ ترجمه ای انجام نمی شود: `app/services/translate.py` فقط در مسیر GameBanana (`gb_pipeline.py`) و `import_mods.py` صدا زده می شود. پیش نویس pending با همان متن انگلیسی استیم ساخته می شود.
- متن های ثابت انگلیسی که در خروجی می مانند: برچسب نیازمندی ها در `link_import.format_requirements`، برچسب های نیازمندی استیم، ژانرها (برچسب ها)، دسته بندی ها، برچسب نظرها، و چند کد و جزئیات انگلیسی لاگ رویداد (audit) که در فضای مالک دیده می شود.
- یک نمونه واقعی متن انگلیسی کراولر داخل ریپو هست: پاراگراف انگلیسی توضیح بازی و خط نیازمندی های انگلیسی داخل `tests/fixtures/par30_primal_pursuit.json`. ترجمه و بازبینی آن در بخش ۶ آمده است.
- پیام ها و پنل های خود کراولر (اعلان ها، خطاها، برچسب های صفحه admin/auto-import و بخش کراولر در admin/downloads) از قبل فارسی اند و متن انگلیسی قابل ترجمه در آن ها نیست، به جز چند مورد که در بخش ۷ آمده است.
- ترجمه در کد به مسیر کراولر وصل نشده است؛ پیشنهاد جای اتصال و نکته های تست در بخش ۹ آمده است.

## قواعد ترجمه (هم راستا با `translate.py` و سلیقه مالک)

- فارسی راست به چپ، طبیعی و روان؛ بدون نیم فاصله.
- واژه های فنی انگلیسی می مانند: Mod, Mods, Skin, Skins, Fix, Fixes, Patch, Patches, Patch Notes, Update, Updates, HUD, Map, Model, Script, Config, Gameplay, FPS, UI, DLC, Beta, Alpha, OST, NPC. (همان `KEEP_TERMS` در `translate.py`.) برای DirectX، VR، HDR، PvP، Source SDK، Steam، Par30Games و GameQ هم همین طور.
- بخش Changelog هرگز ترجمه نمی شود: اگر متن سرتیتر `Changelog` / `Change log` / `Changes` / `Version history` / `Update history` / `Update notes` / `What's new` داشت، از همان سرتیتر به بعد عین متن انگلیسی می ماند. (هم `split_changelog` در `translate.py`.)
- نام بازی، نام سازنده و ناشر، نشانی ها، کدها و جای گذاری ها دست نمی خورند.
- نام محصول ها و سرویس های استیم ترجمه نمی شوند (Steam, Steam Workshop, Steam Cloud, Remote Play Together, SteamVR) و در فارسی فقط «استیم» برای نام پلتفرم می آید.
- اعداد در متن فارسی یک دست می شوند؛ در مقادیر فنی (مثل `Windows 7` یا `Intel HD 4000`) عدد و نام همان طور که هست می ماند.

## جاهایی که بررسی شد

- `docs/PALLY-COORDINATION.md`
- `Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/api/steam_crawler.py`, `app/services/steam_crawl.py`, `app/services/steam_import.py`, `app/api/steam_import.py`, `app/services/steam_sync.py`
- `app/services/auto_import.py`, `app/api/auto_import.py`, `app/services/par30_json_import.py`, `app/services/par30_steam_map.py`
- `app/services/link_import.py`, `app/api/link_import.py`, `app/services/translate.py`
- `scripts/match_par30_steam.py`, `scripts/telegram_releases_sync.py`
- `ops/crawlsrc.py`, `ops/weekly_crawler.py`, `ops/crawlstat.py`, `ops/greview.py`, `tools/crawler_fix.py`, `ops/fetch_telegram_pages.py`
- `.github/workflows/crawl-telegram.yml`, `crawler-fix.yml`, `crawlsrc-patch.yml`, `ops-crawl-src.yml`, `ritro-weekly.yml`
- فرانت: `src/routes/admin/downloads/+page.svelte`, `src/routes/admin/auto-import/+page.svelte`, `src/routes/admin/owner/+page.svelte`, `src/lib/components/ListingPage.svelte`, `src/lib/display.ts`
- `tests/fixtures/par30_primal_pursuit.json`, `tests/test_r113_par30_clean_pure.py`
- `ownerfix/`، `scripts/` و جست وجوی کل ریپو برای رشته های انگلیسی

نکته: `crawl-telegram.yml` کراول کانال های تلگرام است، نه استیم؛ انگلیسی آن فقط نام مرحله های ورک فلو و پیام کامیت است (در صفحه سایت دیده نمی شود). `crawlsrc.py` و `weekly_crawler.py` هم عنوان و خلاصه فارسی می سازند (به جز چند نیم فاصله در متن تولیدی که در بخش ۸ آمده).

---

## ۱) برچسب های نیازمندی ها (Requirements)

برچسب های `link_import._REQ_FIELDS` که در `format_requirements` داخل فیلدهای `requirements_min` / `requirements_recommended` و بدنه مطلب نوشته می شوند:

| انگلیسی | فارسی | نکته بازبینی |
|---|---|---|
| OS | سیستم عامل | مقدار (مثل Windows 7) دست نمی خورد |
| Processor | پردازنده | مقدار فنی دست نمی خورد |
| Memory | حافظه | RAM داخل مقدار می ماند |
| Graphics | کارت گرافیک | |
| DirectX | DirectX | نام فنی می ماند |
| Network | شبکه | |
| Storage | فضای ذخیره سازی | بدون نیم فاصله |
| Sound Card | کارت صدا | از برچسب های استیم |
| Additional Notes | توضیحات بیشتر | از برچسب های استیم |
| VR Support | پشتیبانی VR | VR می ماند |

عبارت های ثابت استیم که در `pc_requirements` می آیند (پس از `html_to_text`):

| انگلیسی | فارسی | نکته بازبینی |
|---|---|---|
| Minimum: | حداقل: | سرتیتر بلوک نیازمندی |
| Recommended: | پیشنهادی: | سرتیتر بلوک نیازمندی |
| Requires a 64-bit processor and operating system | به پردازنده و سیستم عامل ۶۴ بیتی نیاز دارد | خط اول رایج استیم و بعضی صفحه های پارسی |
| OS: / OS *: | سیستم عامل: | ستاره حذف می شود |
| Processor: | پردازنده: | |
| Memory: | حافظه: | |
| Graphics: | کارت گرافیک: | |
| DirectX: | DirectX: | |
| Network: | شبکه: | |
| Storage: | فضای ذخیره سازی: | |
| Broadband Internet connection | اتصال اینترنت پرسرعت | مقدار رایج Network |
| 3 GB available space | ۳ گیگابایت فضای خالی | الگو: `<حجم> available space` |
| Version 11 / Version 12 | نسخه 11 / نسخه 12 | عدد همان می ماند |
| 2 GB RAM | ۲ گیگابایت رم | RAM فنی می ماند یا «رم» |
| or newer | یا جدیدتر | |

نکته تست: `tests/test_r113_par30_clean_pure.py` برچسب های انگلیسی `OS:`، `Storage:` و ... را انتظار دارد. پس اگر ترجمه اضافه شود، در لایه ساخت پیش نویس یا نمایش باشد یا تست ها با آن هماهنگ شوند.

## ۲) ژانرهای استیم (برچسب های مطلب)

ژانرهای رسمی فروشگاه استیم که `steam_import.genre_tag_names` آن ها را برچسب می کند:

| انگلیسی | فارسی | نکته بازبینی |
|---|---|---|
| Action | اکشن | با `display.ts` یکی است |
| Adventure | ماجراجویی | |
| Casual | سرگرمی | |
| Indie | ایندی | |
| Massively Multiplayer | ام ام او | |
| Racing | مسابقه ای | |
| RPG | نقش آفرینی | |
| Simulation | شبیه سازی | |
| Sports | ورزشی | |
| Strategy | استراتژی | |
| Early Access | دسترسی زودهنگام | |
| Free to Play | رایگان | |
| Animation & Modeling | انیمیشن و مدل سازی | نرم افزار استیم |
| Audio Production | تولید صدا | نرم افزار استیم |
| Design & Illustration | طراحی و تصویرسازی | نرم افزار استیم |
| Education | آموزش | نرم افزار استیم |
| Game Development | توسعه بازی | نرم افزار استیم |
| Photo Editing | ویرایش عکس | نرم افزار استیم |
| Software Training | آموزش نرم افزار | نرم افزار استیم |
| Utilities | ابزارها | نرم افزار استیم |
| Video Production | تولید ویدیو | نرم افزار استیم |
| Web Publishing | انتشار وب | نرم افزار استیم |

برچسب های ژانری پرکاربرد دیگر که در `frontend/src/lib/display.ts` ترجمه دارند (مرجع نمایش سایت؛ بدون نیم فاصله):

Action Tag: اکشن، Adventure: ماجراجویی، RPG: نقش آفرینی، Indie: ایندی، Metroidvania: مترویدوانیا، Shooter: شوتر، Strategy: استراتژی، Simulation: شبیه سازی، Horror: ترسناک، Puzzle: پازل، Platformer: پلتفرمر، Open World: جهان باز، Survival: بقا، Racing: مسابقه ای، Sports: ورزشی، Fighting: مبارزه ای، Casual: سرگرمی، Sandbox: سندباکس، Roguelike: روگ لایت، Visual Novel: ویژوال ناول، Stealth: مخفی کاری، MMO: ام ام او، Multiplayer: چند نفره، Singleplayer: تک نفره، Story Rich: داستان محور، Anime: انیمه، Pixel Graphics: پیکسل آرت، Music: موسیقی، Sci-fi: علمی تخیلی، Fantasy: فانتزی، Mystery: معمایی، Comedy: کمدی، Arcade: آرکید، Crafting: ساخت و ساز، Exploration: اکتشاف، Zombie: زامبی، Cyberpunk: سایبرپانک، Western: وسترن، Military: نظامی، Physics: فیزیک، Detective: کارآگاهی، Card Game: بازی کارتی، Gore: خونین، Violence: خشونت، Mature: بزرگسال، Early Access: دسترسی زودهنگام، Free to Play: رایگان، Story: داستانی، Dungeon Crawler: دانجن کرالر، Souls-like: سولزلایک، Hack and Slash: هک اند اسلش، Beat 'em Up: بیت ام آپ، Tower Defense: تاور دیفنس، Turn Based: نوبتی، Real Time: زمان واقعی، Atmospheric: جوی، Funny: طنز، Cute: بامزه، Relaxing: آرامش بخش، Dark: تاریک، Colorful: رنگی، Difficult: سخت، Fast-Paced: سریع، Female Protagonist: قهرمان زن، Multiple Endings: پایان چندگانه، Choices Matter: انتخاب موثر.

خطای بازبینی در `display.ts`: برچسب `pvp` الان «جی پی پی» ترجمه شده که غلط است؛ باید `PvP` بماند (واژه فنی) و مقدار نمایشی هم `PvP` باشد.

## ۳) دسته بندی های استیم (بخش «دسته بندی ها» در صفحه بازی)

برچسب های رایج دسته بندی که `steam_sync.fetch_profile` از استیم می گیرد و در صفحه نمایش داده می شود:

| انگلیسی | فارسی | نکته بازبینی |
|---|---|---|
| Single-player | تک نفره | |
| Multi-player | چند نفره | |
| PvP | PvP | فنی، ترجمه نشود |
| Online PvP | PvP آنلاین | |
| LAN PvP | PvP شبکه محلی | |
| Shared/Split Screen PvP | PvP صفحه تقسیم شده | |
| Co-op | همکاری | |
| Online Co-op | همکاری آنلاین | |
| LAN Co-op | همکاری شبکه محلی | |
| Shared/Split Screen Co-op | همکاری صفحه تقسیم شده | |
| Shared/Split Screen | صفحه تقسیم شده | |
| Remote Play Together | Remote Play Together | نام سرویس استیم |
| Remote Play on Phone | Remote Play روی موبایل | |
| Remote Play on Tablet | Remote Play روی تبلت | |
| Remote Play on TV | Remote Play روی تلویزیون | |
| Steam Achievements | دستاوردهای استیم | |
| Steam Trading Cards | کارت های معاملاتی استیم | |
| Steam Workshop | کارگاه استیم | |
| Steam Cloud | فضای ابری استیم | |
| Steam Leaderboards | جدول امتیازات استیم | |
| Steam Families | خانواده استیم | |
| Steam Family Sharing | اشتراک گذاری خانوادگی استیم | |
| Family Sharing | اشتراک گذاری خانوادگی | |
| Steam Turn Notifications | اعلان نوبت استیم | |
| Steam Rich Presence | Rich Presence استیم | |
| Steam Timeline | تایم لاین استیم | بدون نیم فاصله |
| Stats | آمار | |
| Full controller support | پشتیبانی کامل از دسته | |
| Partial Controller Support | پشتیبانی نسبی از دسته | |
| Captions available | زیرنویس ها موجود است | |
| Commentary available | توضیح صوتی موجود است | |
| Includes level editor | شامل ویرایشگر مرحله | |
| Includes Source SDK | شامل Source SDK | Source SDK می ماند |
| HDR available | HDR موجود است | HDR می ماند |
| VR Supported | پشتیبانی از VR | VR می ماند |
| VR Only | فقط VR | |
| TrackIR support | پشتیبانی TrackIR | |
| Stereo Sound | صدای استریو | |
| Surround Sound | صدای فراگیر | |
| Mouse only | فقط موس | |
| Keyboard only | فقط کیبورد | |
| Gamepad | دسته بازی | |
| Touch | لمسی | |
| Cross-Platform Multiplayer | چند نفره چند سکویی | |
| In-App Purchases | خرید درون برنامه ای | |
| Valve Anti-Cheat enabled | Valve Anti-Cheat فعال است | نام فنی می ماند |

هر برچسب تازه ای که در این جدول نبود، انگلیسی بماند و برای افزودن به همین جدول در بازبینی ثبت شود.

## ۴) برچسب های نظرهای استیم (`review.label` در صفحه بازی)

`steam_sync._fetch_review_summary` مقدار `review_score_desc` استیم را عینا در `steam_profiles` ذخیره می کند و در صفحه بازی («نظرهای استیم») نشان داده می شود:

| انگلیسی | فارسی | نکته بازبینی |
|---|---|---|
| Overwhelmingly Positive | فوق العاده مثبت | بدون نیم فاصله |
| Very Positive | خیلی مثبت | |
| Positive | مثبت | |
| Mostly Positive | بیشتر مثبت | |
| Mixed | ترکیبی | |
| Mostly Negative | بیشتر منفی | |
| Negative | منفی | |
| Very Negative | خیلی منفی | |
| Overwhelmingly Negative | فوق العاده منفی | |
| No user reviews | هنوز نظری ثبت نشده | |
| Need more user reviews to generate a score | برای نمایش امتیاز به نظرهای بیشتری نیاز است | |
| User Reviews | نظرهای کاربران | |

تعداد نظر و درصد مثبت (مثل «۱٬۲۳۴ نظر · ۸۷٪ مثبت») از قبل فارسی است.

## ۵) تاریخ انتشار، سازنده و ناشر

- `release_date` استیم انگلیسی است و در صفحه عینا نمایش داده می شود (مثل `Oct 26, 2023`). نام ماه ها به فارسی:

| انگلیسی | فارسی |
|---|---|
| Jan | ژانویه |
| Feb | فوریه |
| Mar | مارس |
| Apr | آوریل |
| May | مه |
| Jun | ژوئن |
| Jul | ژوئیه |
| Aug | اوت |
| Sep | سپتامبر |
| Oct | اکتبر |
| Nov | نوامبر |
| Dec | دسامبر |

قالب پیشنهادی: `26 Oct, 2023` → «۲۶ اکتبر ۲۰۲۳». عبارت های استیم: `Coming soon` → «به زودی»، `To be announced` / `TBA` → «اعلام نشده»، `Q1 2024` → «فصل اول 2024».
- `developers` و `publishers`: اسم خاص، ترجمه نمی شوند. علامت های ™ و ® هم می مانند.
- `metacritic.score`: عدد می ماند؛ صفحه خودش «X از ۱۰۰» نشان می دهد.

## ۶) متن پویا از استیم (خلاصه، توضیح، بدنه) و نمونه داخل ریپو

فیلدهای `summary` (از `short_description`)، `description` (از `short_description`) و `body` (از `about_the_game`) وقتی توضیح فارسی صفحه منبع نباشد از استیم پر می شوند. این متن ها باید فارسی شوند (یا در ساخت پیش نویس، یا در نمایش) با رعایت قواعد بخش قبل: واژه های فنی انگلیسی، Changelog دست نخورده.

نمونه واقعی داخل ریپو — پاراگراف انگلیسی در `tests/fixtures/par30_primal_pursuit.json` (توضیح بازی که در متن صفحه وارد می شود):

منبع انگلیسی:
> A wild and wacky animal racer, Primal Pursuit throws players into deadly race tracks in an ancient competition to reign as the supreme clan. Harness your mount’s powerful abilities to fight to the front of the pack while avoiding numerous traps and perils. Up to 12 players can compete in the races. Play single player or split-screen (up to 4 players) in epic tournaments, compete on the leader boards in time trials, battle others online or create your own lobby with friends and custom rules.

ترجمه پیشنهادی:
> Primal Pursuit یک بازی مسابقه ای با حیوانات، پر از هیجان و شوخی است که بازیکنان را وارد رقابت های مرگبار در مسیری باستانی می کند تا به قبیله برتر تبدیل شوند. توانایی های قوی حیوان خود را به کار بگیرید و در حالی که از تله ها و خطرهای زیاد دوری می کنید، برای رسیدن به جلوی دسته بجنگید. تا ۱۲ بازیکن می توانند در این مسابقه ها رقابت کنند. تک نفره یا صفحه تقسیم شده (تا ۴ بازیکن) در تورنمنت های حماسی بازی کنید، در مسابقه های زمان سنج از جدول امتیازات بالا بروید، آنلاین با دیگران بجنگید یا لابی خود را با دوستان و قوانین دلخواه بسازید.

نکته های بازبینی این ترجمه:
- `animal racer` → «بازی مسابقه ای با حیوانات» (نه ترجمه تحت اللفظی «مسابقه دهنده حیوان»).
- `supreme clan` → «قبیله برتر».
- `mount` → «حیوان» (وسیله مسابقه).
- `leader boards` → «جدول امتیازات»؛ `time trials` → «مسابقه های زمان سنج»؛ `split-screen` → «صفحه تقسیم شده»؛ `lobby` → «لابی»؛ `custom rules` → «قوانین دلخواه».
- `Primal Pursuit` اسم بازی است و انگلیسی می ماند؛ عددها فارسی شده اند؛ نیم فاصله نیست.

نمونه واقعی دوم — خط نیازمندی انگلیسی در همان فایل:

منبع انگلیسی:
> Requires a 64-bit processor and operating system OS : Windows 7 Processor: 64 bit Memory: 2 GB RAM Graphics: Intel HD 4000 Series DirectX: Version 11 Network: Broadband Internet connection Storage: 3 GB available space

ترجمه پیشنهادی (خط به خط با برچسب های فارسی بخش ۱):
> به پردازنده و سیستم عامل ۶۴ بیتی نیاز دارد
> سیستم عامل: Windows 7
> پردازنده: 64 bit
> حافظه: 2 GB RAM
> کارت گرافیک: Intel HD 4000 Series
> DirectX: نسخه 11
> شبکه: اتصال اینترنت پرسرعت
> فضای ذخیره سازی: 3 GB فضای خالی

نکته بازبینی: مقادیر فنی (Windows 7, 64 bit, Intel HD 4000 Series, 2 GB RAM, 3 GB) ترجمه نمی شوند؛ فقط برچسب ها و عبارت های عمومی فارسی می شوند. در جدول بخش ۱، «فضای ذخیره سازی: 3 GB فضای خالی» بهتر است به «فضای ذخیره سازی: ۳ گیگابایت فضای خالی» تبدیل شود که در متن فارسی طبیعی تر است.

## ۷) رشته های انگلیسی در مراحل بازبینی و لاگ رویداد (audit)

پنل review (صف «در انتظار بررسی») و پیام های کراولر فارسی اند. اما دو جا متن انگلیسی به صفحه بازبینی می رسد:

### الف) کدهای audit که در «فضای مالک» بدون ترجمه دیده می شوند

`ACTION_LABELS` در `src/routes/admin/owner/+page.svelte` این کدها را ندارد و `actionLabel` آن ها را به شکل خام (`admin · steam_crawler_draft`) نشان می دهد. ترجمه پیشنهادی برای افزودن:

| کد انگلیسی | فارسی |
|---|---|
| admin.steam_crawler_draft | پیش نویس کراولر استیم |
| admin.steam_crawler_done | پایان اجرای کراولر استیم |
| admin.steam_crawler_start | شروع کراولر استیم |
| admin.steam_crawler_settings | تنظیمات کراولر استیم |
| admin.steam_crawler_stop | توقف کراولر استیم |
| admin.steam_crawler_par30_map | به روزرسانی نقشه Par30 به استیم |
| admin.auto_import_start | شروع کراول خودکار بازی ها |
| admin.auto_import_match | مچ کراول خودکار بازی ها |
| admin.auto_import_stop | توقف کراول خودکار بازی ها |
| admin.auto_import_done | پایان کراول خودکار بازی ها |
| admin.auto_import_draft | پیش نویس کراول خودکار بازی ها |
| admin.par30_json_import | ورود فایل JSON پار ۳۰ |

### ب) جزئیات انگلیسی audit که در «جزئیات» رویداد نشان داده می شود

| متن انگلیسی فعلی | متن فارسی پیشنهادی |
|---|---|
| `appid {appid} listing {id} from {site}` | `شناسه استیم {appid} · مطلب {id} · از {site}` |
| `run {id}: created {a}, skipped {b}, failed {c}, processed {d}` | `اجرای {id}: ساخته شده {a}، ردشده {b}، ناموفق {c}، پردازش شده {d}` |
| `enabled {True/False} window {start}..{end}` | `روشن: {بله/خیر} · بازه {start} تا {end}` |
| `run {id} max {n}` | `اجرای {id} · سقف {n}` |
| `stopped` / `already idle` | `متوقف شد` / `از قبل بی کار بود` |
| `refresh started` | `به روزرسانی شروع شد` |
| `run {id} ({mode}): posts {n}, matched {m}, unmatched {u}` | `اجرای {id} ({mode}): پست {n}، مچ {m}، بدون مچ {u}` |
| `run {id} ({mode}): created {a}, skipped {b}, failed {c}, processed {d}` | `اجرای {id} ({mode}): ساخته شده {a}، ردشده {b}، ناموفق {c}، پردازش شده {d}` |
| `{source}: total {t}, created {a}, updated {u}, skipped {s}, failed {f} (dry run)` | `{source}: کل {t}، ساخته شده {a}، به روز {u}، ردشده {s}، خطا {f} (بررسی خشک)` |
| `{n} listings` / `from Par30Games` (پایان متن) | `از Par30Games` |

وضعیت های `mode` در `auto_import` (`full` / `match`) در پنل خودشان ترجمه شده اند (`شروع کامل (مچ + پیش نویس)` و `فقط مچ / به روزرسانی نقشه`).

### ج) رشته های داخلی که در صفحه نمی آیند و ترجمه نمی شوند

- کلیدهای خروجی JSON کراولر (`not_farsi_or_mod`, `dup_url`, `no_steam`, `no_live_download`, `no_cover`, `dup_appid`, `dup_title`, ...) در `ops/crawlsrc.py` — فقط کلید آمارند و در پنل دیده نمی شوند.
- رشته های argparse در `scripts/match_par30_steam.py` و پیام های لاگ سرور (`steam crawler worker failed`, ...) — ابزار داخلی/لاگ سرور.
- نام مرحله های ورک فلو در `.github/workflows/*.yml` — فقط در صفحه Actions گیت هاب.
- `no actor (dry ok)` و `crawlsrc.py not found` در `ops/weekly_crawler.py` — فقط در گزارش داخلی ذخیره می شود؛ اگر روزی در پنل نشان داده شد، «حساب مدیر پیدا نشد» و «فایل crawlsrc.py پیدا نشد» شود.

## ۸) بازبینی متن های فارسی تولیدی خود کراولر

- `ops/crawlsrc.py` در `build_payload` این خلاصه ها را می سازد: «فارسی ساز بازی ... همراه با لینک دانلود مستقیم و بررسی شده.» و «مود ... همراه با لینک دانلود مستقیم و بررسی شده.» (در کد فعلی «فارسی ساز» و «بررسی شده» با نیم فاصله نوشته شده اند و خلاف قاعده «بدون نیم فاصله» است). پیشنهاد: همان متن بدون نیم فاصله که بالا آمد. عنوان نرمال شده و نام استیم انگلیسی داخلش می ماند.
- `par30_json_import.py` برچسب های نیازمندی فارسی و بدون نیم فاصله دارد (`سیستم عامل`, `فضای ذخیره سازی`, ...)؛ با جدول بخش ۱ هم راستاست.
- `BODY_FALLBACK` در `steam_crawler.py` و `par30_json_import.py` فارسی و بدون نیم فاصله است.
- پیام های `MESSAGE_*` در `steam_crawl.py`، `steam_import.py`، `steam_sync.py`، `auto_import.py` فارسی اند.

## ۹) مراحل بازبینی پیش نویس کراولر استیم (review)

برای هر پیش نویس pending که کراولر می سازد:

1. عنوان: نام بازی از استیم است (اسم خاص)؛ ترجمه نشود، فقط فاصله و حروف درست باشد. پسوند تکراری یا «بازی» اضافه لازم نیست.
2. خلاصه و توضیح و متن: اگر انگلیسی است ترجمه شود (قواعد بخش قبل)؛ اگر از پارسی گیم فارسی آمده، فقط موخوک (mojibake مثل `Ø`/`Ù`) و تکرار پاراگراف بررسی شود.
3. نیازمندی ها: برچسب ها فارسی طبق بخش ۱؛ مقادیر فنی (Windows 10, GTX 1060, 8 GB RAM, DirectX 12) دست نخورند. بلوک `Minimum`/`Recommended` درست جدا شده باشد.
4. برچسب ها: ژانرهای انگلیسی استیم طبق بخش ۲ فارسی یا با نگاشت `display.ts` نمایش داده شوند؛ برچسب ناشناخته انگلیسی نباید روی کارت و صفحه دیده شود.
5. تصاویر: کاور و گالری از استیم باشد و لود شود (لینک مرده نداشته باشد).
6. لینک های دانلود: برچسب ها مثل «Par30Games: دانلود مستقیم» بماند و لینک زنده تأیید شده باشد.
7. منبع و نشانی صفحه منبع درست باشد.
8. بلوک «اطلاعات استیم» در صفحه: تاریخ انتشار (بخش ۵)، سازندگان/ناشران (بدون ترجمه)، ژانرها و دسته بندی ها (بخش های ۲ و ۳)، متاکریتیک، و برچسب نظرها (بخش ۴).
9. بخش Changelog / Changes / Version history / What's new در متن استیم ترجمه نشده و عینا مانده باشد.
10. خروجی بدون نیم فاصله و با اعداد یک دست باشد؛ متن راست به چپ و بدون به هم ریختگی جهت باشد.
11. بعد از تأیید، وضعیت pending به approved برود و در صورت لزوم تگ های تازه تأیید شوند.

## ۱۰) کارهای باز

- در مسیر کراولر (ساخت پیش نویس) هنوز ترجمه ای انجام نمی شود. جای پیشنهادی: در `steam_crawler._create_draft_from_steam` بعد از `lookup` و قبل از `validate_listing_payload`، با `translate.translate_description` روی `summary`، `description` و `body` (که `KEEP_TERMS` و `split_changelog` را رعایت می کند)؛ نیازمندی ها با نگاشت برچسب های بخش ۱؛ برچسب ها و دسته بندی ها با نگاشت بخش های ۲ و ۳؛ برچسب نظرها با نگاشت بخش ۴. برای پیش نویس های مسیر `auto_import` و `weekly_crawler` هم همین.
- تصمیم با the34kip: ترجمه در زمان ساخت پیش نویس ذخیره شود یا فقط در نمایش (فرانت) اعمال شود؟ چون `tests/test_r113_par30_clean_pure.py` برچسب های انگلیسی `OS:` و `Storage:` را انتظار دارد و `display.ts` هم نگاشت ژانرها را در فرانت دارد.
- دو اصلاح ترجمه در فرانت: `pvp` در `display.ts` («جی پی پی») به `PvP`؛ و افزودن برچسب های فارسی کدهای audit کراولر به `ACTION_LABELS` در صفحه مالک (بخش ۷).
- `ops/crawlsrc.py`: حذف نیم فاصله از خلاصه های تولیدی (بخش ۸).
