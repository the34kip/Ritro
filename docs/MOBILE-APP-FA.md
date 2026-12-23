# Ritro Mobile — طراحی و نقشه API (بدون محتوای دانلود بازی)

تصمیم مالک (۲۴ دسامبر ۲۰۲۶، ۰۲:۰۱–۰۲:۰۲):

- نسخهٔ موبایل **هیچ محتوای دانلود بازی نشان نمی‌دهد**: نه فهرست دانلود، نه فایل، نه لینک دانلود، نه صفحهٔ بازی‌های دانلودی. مسیرهای `/api/downloads*`، `/api/listings`، `/api/feed` و `/api/download/*` در اپ موبایل مسدودند.
- نسخهٔ موبایل فقط این‌ها را دارد: ماینکرفت، فروشگاه RP و کازمتیک (خرید RP و خرید کازمتیک)، دوستان، چت روی شبکهٔ مجازی، صدای گروهی روی شبکهٔ مجازی، بازی با دوستان (LAN مجازی)، شبکهٔ اجتماعی داخلی ریترو (اطلاعیه‌ها/فید)، و مدیر بازی (باز کردن/افزودن بازی).

## سند راه‌انداز

`GET /api/mobile/bootstrap` (عمومی، فقط‌خواندنی): `downloads_allowed: false`، `download_content_visible: false`، فهرست `sections` (minecraft، shop، friends، chat، lan، voice، feed، game_manager) با endpointهای هر بخش، فهرست `blocked_routes` (مسیرهای ممنوع دانلود)، `social_base: /api/launcher`، `shop_base: /api/shop` و `minecraft` (آدرس سرور از env).

`GET /api/mobile/minecraft` آدرس سرور ماینکرفت را از `RITRO_MINECRAFT_HOST`، `RITRO_MINECRAFT_PORT`، `RITRO_MINECRAFT_VERSION` می‌خواند؛ تا وقتی ست نشده باشد `enabled:false` (چیزی جعلی نشان داده نمی‌شود).

## صفحه‌ها (ناوبری پایین، راست‌به‌چپ، تم OLED مشکی/سفید سایت)

1. **خانه / فید** — شبکهٔ اجتماعی داخلی ریترو: اطلاعیه‌ها و پست‌های ریترو، بدون هیچ کارت بازی دانلودی. تا پیاده‌سازی جدول `mobile_posts` و `GET /api/mobile/feed`، فید خالی با پیام «به‌زودی» است.
2. **بازی‌ها (مدیر بازی)** — فهرست بازی‌های ثبت‌شده روی حساب (`GET /api/launcher/library`): همان بازی‌هایی که لانچر روی کامپیوتر نصب یا پیدا کرده و با `POST /api/launcher/library/sync` به حساب وصل کرده است (تک‌تک با `listing_id` و `steam_appid`). دکمهٔ «افزودن بازی» فقط ثبت/اسکن حساب است؛ هیچ فایل یا لینک دانلودی در موبایل نیست.
3. **دوستان** — `GET /api/launcher/social/state` (دوستان، حضور «در حال بازی»، دعوت‌ها، پیام‌های نخوانده) + افزودن با کد دوستی (`POST /api/launcher/friends/add`)، پاسخ (`POST /api/launcher/friends/respond`)، حذف (`POST /api/launcher/friends/remove`).
4. **چت + صدا** — چت متنی `GET/POST /api/launcher/chat/{user_id}`؛ اتاق صوتی WebSocket: `wss://ritrohub.ir/api/launcher/voice/{room}?token=...` (رلهٔ صدای خود سرور ریترو؛ داده از سایت، صوت بین دوستان).
5. **بازی با دوستان (LAN مجازی)** — `POST /api/launcher/lan` برای گزارش شبکه/IP، دعوت با `POST /api/launcher/invites` و پذیرش با `POST /api/launcher/invites/{id}/respond` (شامل `network_id`، `host_zt_ip`، `broadcast`)، عضویت در اتاق `POST /api/launcher/party/join` و وضعیت اتاق `GET /api/launcher/party/{code}`. ZeroTier کامل مثل دسکتاپ روی موبایل نیست؛ روی موبایل دوستان/دعوت/چت/صدا و وضعیت اتاق است و اتصال به بازی از راه شبکهٔ مجازی عضو‌شده روی کامپیوتر/روتر.
6. **فروشگاه** — `GET /api/shop/items` (قیمت RP و بازهٔ عادلانه)، `GET /api/shop/wallet` (موجودی و گردش)، `POST /api/shop/buy` (خرید با RP، قیمت فقط سمت سرور، idempotent)، `GET /api/shop/inventory`، `GET /api/shop/purchases`، `POST /api/shop/purchases/{id}/refund` (درخواست بازگشت → صف تأیید مدیر)، `GET /api/shop/refund-policy`. خرید RP (شارژ ریالی) از درگاه داخلی است و در نسخهٔ بعد به کیف RP وصل می‌شود؛ بسته‌ها در `refund-policy` آمده است.
7. **ماینکرفت** — `GET /api/mobile/minecraft`، نسخه‌های مجاز موبایل و اتصال. دانلود/نصب نسخهٔ موبایل ماینکرفت هم جدا از محتوای دانلود بازی‌های سایت است.

## قواعد پیاده‌سازی

- اپ موبایل هرگز `blocked_routes` را صدا نمی‌زند و هیچ کارت/شماره‌گذاری مربوط به دانلود بازی نشان نمی‌دهد.
- احراز هویت همان حساب ریترو است (کوکی یا `Authorization: Bearer <launcher token>`).
- همهٔ مسیرها از همان سرور ریترو می‌آیند (`/api/launcher/*`، `/api/shop/*`، `/api/mobile/*`)؛ سرور جدا لازم نیست.
- هیچ قابلیت جعلی نیست؛ بخشی که سرویس واقعی ندارد خالی و با وضعیت «به‌زودی» است.

## باقی‌مانده

- جدول و API فید/اطلاعیه‌ها (`GET /api/mobile/feed`، `POST /api/mobile/posts`) + پنل مدیر ارسال اطلاعیه.
- اتصال خرید بستهٔ RP به درگاه پرداخت داخلی.
- صف «باز کردن بازی روی کامپیوتر» از موبایل (جدول `launcher_commands` که لانچر پولینگ کند).
- پل ZeroTier موبایل (SDK یا راهنمای اتصال به شبکهٔ موجود).
