# راه اندازی دروازه box.ritrohub.ir - ریلیز ۷۸

این سند برای سرور دانلود آینده است. در محیط ساخت تست نشده و فقط مراحل را توضیح می دهد.

## ۱) فایل ها

- `static/gate.html` (کپی فرانت) و `app/gate_assets/gate.html` (کپی بک اند) هر دو یک صفحه هستند: پس زمینه مشکی، ویدیو در مرکز صفحه با تگ video و پخش خودکار و بی صدا و حلقه ای، و لینک `Download files` به مسیر `/files.zip`.
- ویدیو در `static/assets/gate/gate.mp4` و کپی بک اند در `app/gate_assets/gate.mp4` است.
- فایل فریب (decoy) در `static/assets/gate/decoy.zip` و کپی بک اند در `app/gate_assets/decoy.zip` است؛ یک زیپ کوچک بی خطر با یک فایل متنی ساختگی.
- کپی بک اند داخل کد برنامه بسته بندی شده و از پوشه آپلود قابل نوشتن خوانده نمی شود. روی سرور مالکیتش را root بگذارید و فقط خواندنی کنید تا از حذف یا جایگزینی در امان بماند:
  ```
  chown -R root:root /opt/ritro/app/gate_assets
  chmod 444 /opt/ritro/app/gate_assets/gate.html /opt/ritro/app/gate_assets/gate.mp4 /opt/ritro/app/gate_assets/decoy.zip
  chmod 555 /opt/ritro/app/gate_assets
  ```

## ۲) سیاست بلاک

- اولین کلیک یا باز کردن لینک فریب از یک IP: بلاک موقت ۲۴ ساعته.
- دومین برخورد همان IP با لینک فریب (بعد از پایان یا دور زدن بلاک موقت): بلاک دائمی.
- IP ها به صورت `deny <ip>;` در `/etc/nginx/blocked-ips.conf` نوشته می شوند. این فایل در بلوک `http` فایل `nginx.conf` include می شود، پس کل سرور (همه سرور بلاک های nginx) آن IP را رد می کند و بعد از ریبوت هم باقی می ماند چون روی دیسک است.
- شمارش برخوردها در `/var/lib/ritro-gate/blocklist.json` ذخیره می شود تا بعد از ریبوت هم شمارش دومین برخورد از دست نرود.
- بلاک موقت با sweep هر ۳۰ ثانیه از فایل nginx برداشته می شود، ولی شمارش قبلی در state می ماند تا برخورد بعدی دائمی شود.

## ۳) دو راه برای اجرای منطق بلاک

### راه الف: کپی بک اند (توصیه شده اگر API روی همین هاست است)

- روت های `GET /gate` و `GET /api/gate` و `GET /gate.html` صفحه دروازه را از `app/gate_assets` می دهند.
- ویدیو از `GET /gate/assets/gate.mp4` سرو می شود.
- مسیرهای `GET /files.zip` و `GET /Download/backup.zip` منطق بلاک را در `app/services/gate_block.py` اجرا می کنند: IP را از `X-Real-IP` یا `X-Forwarded-For` یا اتصال مستقیم می خوانند، برخورد را ثبت می کنند، فایل بلاک را می نویسند، `nginx -t` و `nginx -s reload` می زنند و پاسخ 403 می دهند.
- برای اینکه API بتواند فایل `/etc/nginx/blocked-ips.conf` را بنویسد و nginx را reload کند، کانتینر یا سرویس API باید دسترسی نوشتن روی آن فایل و اجرای `nginx -s reload` را داشته باشد (مثلا اجرا با کاربر مناسب یا والیوم کردن فایل و sudo محدود). اگر این دسترسی نباشد، state ذخیره می شود ولی فایل nginx عوض نمی شود و در لاگ می ماند.
- در این حالت در کانفیگ nginx، مسیر `/files.zip` را به API پروکسی کنید:
  ```
  location = /files.zip {
      proxy_set_header X-Real-IP $remote_addr;
      proxy_pass http://127.0.0.1:8010/files.zip;
  }
  location = /Download/backup.zip {
      proxy_pass http://127.0.0.1:8010/Download/backup.zip;
  }
  ```

### راه ب: nginx استاتیک + تماشاگر لاگ

- در کانفیگ nginx نمونه در `scripts/box_gate/nginx-box.conf.example`، مسیر `/files.zip` فایل `decoy.zip` را می دهد و هر درخواست را در `/var/log/nginx/storage-decoy.log` لاگ می کند.
- اسکریپت `scripts/box_gate/decoy_blocker.py` این لاگ را tail می کند و برای هر خط `gate_block.register_decoy_hit` را صدا می زند؛ همان سیاست: اولی موقت ۲۴ ساعته، دومی دائمی.
- یک systemd unit نمونه:
  ```
  [Unit]
  Description=Ritro storage gate decoy blocker
  After=network.target nginx.service

  [Service]
  ExecStart=/usr/bin/python3 /opt/ritro/gate/decoy_blocker.py --log /var/log/nginx/storage-decoy.log
  Restart=always
  RestartSec=3

  [Install]
  WantedBy=multi-user.target
  ```
- اسکریپت را با `--line "1.2.3.4 ..."` برای تست دستی و با `--sweep` برای پاک کردن بلاک موقت منقضی می شود صدا زد.
- اسکریپت به هیچ پکیج اضافه ای نیاز ندارد؛ فقط کتابخانه استاندارد پایتون.

## ۴) کانفیگ nginx

- در `http { ... }` فایل `/etc/nginx/nginx.conf` این خط را اضافه کنید:
  ```
  include /etc/nginx/blocked-ips.conf;
  ```
  اگر فایل وجود نداشت اول یک فایل خالی با همان مسیر بسازید.
- فایل `scripts/box_gate/nginx-box.conf.example` را به عنوان شروع در `conf.d` بگذارید:
  - `/` صفحه دروازه را نشان می دهد.
  - `/assets/gate/` ویدیو را می دهد.
  - `/files.zip` فایل فریب را می دهد و لاگ می کند (یا به API پروکسی می شود).
  - `/Download/` فایل های دانلود امضا دار را با مسیر `Download/<Kind>/<slug>/<version>` می دهد. بررسی امضای `exp` و `sig` را در همین محل یا در اپ دانلود سرور اضافه کنید: HMAC-SHA256 روی رشته `<path>:<exp>`.
  - بقیه مسیرها 404 هستند.
- بعد از هر تغییر: `nginx -t` و سپس `nginx -s reload`.

## ۵) مسیر دانلود امضا دار

- نگاشت مسیر در یک هلپر در `app/services/download_gate.py` است: `storage_public_path`. خروجی مثل `Download/Localization/Deadlock/v13` است (نوع، نام بازی یا عنوان مطلب، نسخه یا نام فایل).
- در حالت remote آدرس امضا دار از `DOWNLOAD_BASE_URL` ساخته می شود و به شکل `<DOWNLOAD_BASE_URL>/Download/<Kind>/<slug>/<version-or-filename>?exp=...&sig=...` است.
- فایل ها روی سرور دانلود باید زیر `/srv/storage/Download/<Kind>/<slug>/<version-or-filename>` قرار بگیرند.

## ۶) تست نشده

- این دروازه و منطق بلاک در محیط ساخت واقعا اجرا و تست نشده اند (nginx و سرور دانلود اینجا نیستند). منطق ثبت برخورد و سیاست موقت و دائمی با تست خالص پایتون بررسی شده است. بعد از راه اندازی، یک بار با یک IP آزمایشی کلیک روی لینک فریب، بلاک موقت، انقضای آن و برخورد دوم و بلاک دائمی را چک کنید.
