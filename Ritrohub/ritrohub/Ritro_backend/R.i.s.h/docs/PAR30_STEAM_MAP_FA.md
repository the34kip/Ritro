# نقشه Par30Games به Steam و گالری استیم (نسخه ۱۰۸)

این سند کوتاه توضیح می دهد که اسکریپت تطبیق Par30 به Steam چه می کند، نقشه کجا ذخیره می شود، کراولر و ایمپورت لینک چطور از آن استفاده می کنند و پنل مدیر چطور آن را به روز می کند.

## ۱) اسکریپت تطبیق

`scripts/match_par30_steam.py` فهرست پست های Par30Games را می خواند (پیش فرض `https://par30games.net/pc/compact/` و با `--pages` صفحه های بعدی)، عنوان بازی را از عنوان پست در می آورد («دانلود بازی X برای کامپیوتر» -> «X»)، در جستجوی فروشگاه Steam (`/api/storesearch/`) جستجو می کند، کاندیداها را با شباهت توکنی و difflib نمره می دهد و هر برد بالای آستانه (پیش فرض ۸۵) را با `/api/appdetails` تایید می کند. خروجی را در `data/par30_steam_map.json` می نویسد:

```json
{
  "generated_at": "2026-12-21T11:00:00+00:00",
  "count": 2,
  "matches": [
    {"title": "Hollow Knight", "url": "https://par30games.net/8701/hollow-knight/",
     "appid": 367520, "steam_name": "Hollow Knight", "score": 100}
  ]
}
```

اجرای دستی:

```bash
python scripts/match_par30_steam.py --limit 60 --pages 1 --threshold 85 --delay 1 --out data/par30_steam_map.json
```

## ۲) خواندن نقشه در بک اند

`app/services/par30_steam_map.py`:

- مسیر فایل از `PAR30_STEAM_MAP_PATH` (اختیاری) وگرنه `data/par30_steam_map.json` زیر ریشه بک اند.
- فایل را با mtime و حجم کش می کند، پس اجرای تازه اسکریپت بدون ری استارت دیده می شود.
- فرم مقایسه آدرس پست: دامنه کوچک، بدون www و بدون پروتکل، بدون query و اسلش آخر (پس http و https یکسان اند). فرم عنوان: ارقام فارسی یکدست، ی/ک عربی و نیم فاصله یکسان سازی، حروف کوچک، بدون نقطه گذاری.
- `appid_for(url=..., title=...)`: اول با آدرس پست، بعد با عنوان. خروجی `None` یعنی این پست در نقشه نیست.
- فایل نبودن یا خراب بودن فایل هیچ خطایی نمی دهد و نقشه خالی برمی گردد.

## ۳) کجا وصل شده است

- `app/api/link_import.py`: `_steam_art_for_title(title, url=...)` اول `par30_steam_map.appid_for` را نگاه می کند و فقط اگر در نقشه نبود سراغ جستجوی عنوان `steam_import.match_title` می رود. این مسیر هم در «افزودن با لینک» و هم در کراول GameQ استفاده می شود.
- `app/api/steam_crawler.py`: در `_worker` وقتی یک پست ایرانی پیدا شد، اگر همان پست در نقشه App ID داشته باشد و با App ID فعلی فرق کند، App ID موثر عوض می شود (`effective_appid`)، lookup استیم دوباره گرفته می شود و بعد چک تکراری بودن و ساخت پیش نویس با همان App ID انجام می شود.
- `app/services/link_import.py`: `read_link` برای لینک استیم حالا `trailers` را هم برمی گرداند.

## ۴) گالری استیم در پیش نویس ها

`app/services/gallery_media.py` از یک lookup استیم گالری می سازد:

- تریلرها (`lookup["trailers"]`) فقط لینک خارجی mp4/webm هستند و هرگز دانلود یا ذخیره نمی شوند.
- هر تصویر جهت (`square` / `portrait` / `landscape`) از اندازه شناخته شده آدرس یا اندازه واقعی می گیرد؛ نسبت های افراطی تر از ۳:۱ کنار گذاشته می شوند.
- پوستر، هدر و لوگو اگر ذخیره سازی از راه دور روشن باشد (`DOWNLOAD_STORAGE_MODE=remote` و `DOWNLOAD_BASE_URL`) با Pillow به WebP کیفیت ۸۰ (با حفظ شفافیت) تبدیل و روی سرور دانلود در `Images/steam/<appid>/<kind>.webp` آپلود می شوند؛ در غیر این صورت لینک خود استیم می ماند. متغیرهای اختیاری `DOWNLOAD_UPLOAD_URL` و `DOWNLOAD_UPLOAD_TOKEN` (هدر Bearer) هم پشتیبانی می شوند.
- اسکرین شات ها همیشه لینک خارجی استیم می مانند و فقط جهتشان ثبت می شود.
- هر خطای شبکه یا Pillow نادیده گرفته می شود و لینک استیم جایگزین می شود.

`gallery_media.build_gallery` در هر سه مسیر ساخت پیش نویس صدا زده می شود: `steam_crawler._create_draft_from_steam`، شاخه استیم `link_import` و `_create_gameq_listing`. فیلد `gallery_media` در بدنه خام JSON ذخیره می شود (`DownloadListing.gallery_media`، مهاجرت `0078_listing_gallery_media`) و `normalize_gallery_media` در `app/services/downloads.py` ورودی را پاکسازی می کند: آدرس خراب آن ردیف را دور می اندازد نه کل ذخیره را، مسیرهای محلی `/data/...` و `/assets/...` را قبول می کند، تکراری ها را حذف می کند، سقف ۱۲ ردیف دارد و نوع و جهت و اندازه را قطعی می کند.

## ۵) مسیرهای پنل مدیر

- `GET /api/admin/steam-crawler/par30-map`: وضعیت نقشه (`exists`, `path`, `count`, `generated_at`, `modified_at`, `sample`) و وضعیت آخرین اجرای اسکریپت (`refresh`).
- `POST /api/admin/steam-crawler/par30-map/refresh`: اجرای `scripts/match_par30_steam.py` در یک ترد پس زمینه با `subprocess`. بدنه اختیاری: `limit` (۱ تا ۵۰۰، پیش فرض ۶۰)، `pages` (۱ تا ۲۰، پیش فرض ۱)، `threshold` (۵۰ تا ۱۰۰، پیش فرض ۸۵) و `delay` (۰ تا ۱۰، پیش فرض ۱). اگر اجرای قبلی تمام نشده باشد پاسخ ۴۰۹ می دهد و اگر اسکریپت پیدا نشود ۴۰۴. اجرا و پایانش در جداول audit ثبت می شود.

## ۶) تست ها

`tests/test_r108_par30_steam_gallery_pure.py` بدون شبکه و دیتابیس اجرا می شود:

```bash
PYTHONPATH=. python tests/test_r108_par30_steam_gallery_pure.py
```

پوشش: یکسان سازی آدرس و عنوان، خواندن نقشه از آدرس و عنوان، اولویت آدرس، نمونه و کش و به روز شدن فایل، فایل غایب و خراب، جهت و اندازه شناخته شده، رد نوارهای افراطی، تبدیل WebP با شفافیت، ساخت گالری خارجی و ذخیره WebP روی سرور دانلود با fetch و uploader جعلی، برگشت به لینک استیم وقتی fetch یا آپلود خطا می دهد، پاکسازی `gallery_media` با آدرس خراب، و بررسی سیم کشی کراولر و ایمپورت لینک و دو مسیر پنل.
