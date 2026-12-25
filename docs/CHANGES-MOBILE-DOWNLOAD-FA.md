# تغییرات این دور: موبایل (PWA)، صفحه /download، فروشگاه RP

## بک اند

- `app/main.py`: روترهای `rp_shop` (فروشگاه RP، ادمین فروشگاه) و `mobile_app` (بوت استرپ موبایل)
  وصل شدند. علت 404 بودن `/api/shop/items` و `/api/shop/refund-policy` همین وصل نبودن بود.
- `tests/test_shop_mobile_routes.py`: تست های مسیرها و پاسخ سیاست بازگشت و بوت استرپ موبایل.

## فرانت سایت

- بخش موبایل `/m` (PWA): `src/mobile.css`، `src/routes/m/+layout.svelte` و صفحه های
  `/m`، `/m/games`، `/m/friends`، `/m/chat/[id]`، `/m/shop`، `/m/minecraft`، `/m/lan`، `/m/me`.
- `static/manifest-mobile.webmanifest` با `start_url: /m` و `src/routes/m/+layout.svelte`
  هنگام ورود به `/m` لینک manifest را عوض می کند.
- `static/sw.js`: نسخه به `ritro-v6`، پیش کش manifest موبایل.
- `src/routes/+layout.svelte`: مسیر `/m` بدون هدر/داک/فوتر دسکتاپ رندر می شود.
- `src/routes/download/+page.svelte` و `+page.ts`: صفحه دانلود ویندوز + موبایل (مثل صفحه دانلود استیم)
  با خواندن `static/launcher/launcher.json` و `mobile.json` و فهرست نسخه های گیت هاب.
- `static/launcher/mobile.json`: وضعیت فعلی APK (به زودی) و مسیر PWA.
- `SiteFooter.svelte`: لینک «دانلود لانچر» به `/download` رفت (به جای لینک مستقیم exe).

## اپ موبایل

- `MobileApp/`: اسکلت Capacitor (package.json، capacitor.config.ts، www/index.html، README).
- `docs/MOBILE-APP-SKELETON-FA.md`: مشخصات صفحه ها، API ها، قاعده بدون دانلود و مراحل ساخت APK.
