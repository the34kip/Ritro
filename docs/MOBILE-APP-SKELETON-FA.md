# اسکلت و مشخصات اپ موبایل ریترو (بدون دانلود بازی)

تاریخ: 2026-12-25 — مکمل `docs/MOBILE-APP-FA.md` و `docs/MOBILE-UX-SPEC-FA.md`

## تصمیم این دور

- نسخه وب قابل نصب (PWA) موبایل در مسیر `/m` سایت ساخته شد: صفحه سفارشی موبایل با نوار بالا،
  نوار پایین 5 تب (خانه، کتابخانه، دوستان، فروشگاه، پروفایل) و manifest جدا
  (`/manifest-mobile.webmanifest` با `start_url: /m`).
- صفحه `/download` (شبیه صفحه دانلود استیم) ساخته شد: کارت ویندوز از `static/launcher/launcher.json`،
  کارت موبایل با نصب PWA و جای APK از `static/launcher/mobile.json`، نیازمندی ها و فهرست نسخه ها.
- API فروشگاه RP (`/api/shop/items`، `/api/shop/refund-policy` و بقیه) در `main.py` وصل شد
  تا 404 ندهد؛ `/api/mobile/bootstrap` هم وصل شد.
- اسکلت اپ Capacitor در پوشه `MobileApp/` گذاشته شد (پوسته دور `https://ritrohub.ir/m`).

## صفحه های موبایل و API

| صفحه | API | توضیح |
|---|---|---|
| `/m` | `GET /api/mobile/bootstrap`، `GET /api/mobile/minecraft` | خانه، بخش ها، وضعیت سرور ماینکرفت، فید «به زودی» |
| `/m/games` | `GET /api/launcher/library` | بازی های ثبت شده روی حساب (بدون دانلود) |
| `/m/friends` | `GET /api/launcher/social/state`، `POST friends/add\|respond\|remove`، `POST invites/{id}/respond` | دوستان، درخواست ها، دعوت ها، چت |
| `/m/chat/[id]` | `GET/POST /api/launcher/chat/{user_id}` | چت متنی با دوست |
| `/m/lan` | `GET social/state`، `POST /api/launcher/lan`، `POST party/join`، `GET party/{code}` | LAN مجازی، اتاق و دعوت |
| `/m/shop` | `GET /api/shop/items`، `wallet`، `buy`، `purchases`، `purchases/{id}/refund`، `refund-policy` | فروشگاه RP و کازمتیک با بازگشت تاییدمدیر |
| `/m/minecraft` | `GET /api/mobile/minecraft` | آدرس سرور ماینکرفت از env |
| `/m/me` | `social/state`، `shop/wallet`، `launcher/library`، `POST /api/auth/logout` | پروفایل، کیف RP، نصب PWA، خروج |
| `/download` | `static/launcher/launcher.json`، `mobile.json`، releases گیت هاب | دانلود ویندوز و موبایل |

## قاعده بدون دانلود بازی

- در کل درخت `/m` هیچ فراخوانی به `/api/downloads`، `/api/download`، `/api/listings`، `/api/feed` نیست.
- لینک صفحه های `/downloads/[slug]` در موبایل نیست؛ کارت کتابخانه فقط عنوان و نسخه نشان می دهد.
- `GET /api/mobile/bootstrap` فهرست `blocked_routes` را برمی گرداند و کلاینت باید به آن پایبند بماند.

## اپ Capacitor (`MobileApp/`)

- `capacitor.config.ts`: `appId: ir.ritrohub.mobile`، `server.url: https://ritrohub.ir/m`.
- `www/index.html`: صفحه fallback که به `/m` هدایت می کند.
- ساخت APK نیاز به Android Studio دارد: `cd MobileApp && npm install && npx cap add android && npx cap sync android`.
- چت/صدا/LAN/فروشگاه از همان سرور ریترو می آیند؛ سرور جدا لازم نیست.

## باقی مانده

- build واقعی APK و تست نصب روی اندروید؛ بعد از آن `static/launcher/mobile.json` با `available:true`،
  `version` و `apk` به روز شود تا دکمه APK در `/download` ظاهر شود.
- فید و اطلاعیه های موبایل (`GET /api/mobile/feed`) و جدول پست ها.
- اتصال خرید بسته RP به درگاه پرداخت داخلی.
- اتصال واقعی ZeroTier روی موبایل یا راهنمای اتصال به شبکه عضو شده روی کامپیوتر/روتر.
