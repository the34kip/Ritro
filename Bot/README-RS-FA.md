# ربات ریت - نسخه Rust

پورت ربات تلگرام «ریت» (@Ritro_peak_bot) از پایتون به Rust. یک باینری مستقل و کم مصرف که همان کارهای ربات پایتونی را انجام می دهد:

- long polling تلگرام با getUpdates و ارسال پیام با Markdown و پیش نمایش لینک
- موتور جست وجوی آرشیو: خواندن صفحه های عمومی t.me/s کانال ها، پارس پست ها، ایندکس JSON ماندگار، تازه سازی پس زمینه، جست وجوی ?q کانال ها
- تطبیق نام فارسی با نام لاتین (هالونایت و هالو نایت به Hollow Knight)، فاز و رتبه بندی (تطابق دقیق، شامل، آوایی)، اولویت پست دارای فایل، حذف تکراری بین کانال ها، 3 نتیجه در چت خصوصی و 2 نتیجه در گروه
- قالب پاسخ یکسان با نسخه پایتون: سربرگ «بات فارسی ساز یاب»، بخش هر کانال، «جای یک» به همراه لینک پست، بخش سایت، و پاورقی
- تریگرهای گروه (پاسخ به ربات، منشن، سوال فارسی ساز)، محدودیت ضد اسپم 10 ثانیه ای، خط تبلیغ در چت خصوصی، دستورهای rit و help و start
- کتابخانه فایل های تلگرام (کانال کتابخانه) و ذخیره آن در JSON
- همگام سازی با سایت از طریق POST /api/bot/sync با کلید Bearer

## پیش نیازها

- Rust پایدار از طریق rustup:

```bash
curl https://sh.rustup.rs -sSf | sh
source "$HOME/.cargo/env"
```

- در سرور خارج از ایران فقط اینترنت آزاد برای telegram.org و ritrohub.ir لازم است. TLS با rustls داخل باینری است و به OpenSSL سیستم وابسته نیست.

## ساخت

```bash
cd ritro-bot-rs
cargo build --release
```

باینری در `target/release/ritro-bot-rs` ساخته می شود.

## تنظیمات محیطی

نمونه را از `.env.example` کپی کن و مقادیر را پر کن:

- `RIT_BOT_TOKEN` توکن ربات (یا `RIT_TELEGRAM_TOKEN`)
- `RIT_BOT_PROXY` پروکسی http یا https اختیاری (پروکسی socks پشتیبانی نمی شود)
- `RIT_BOT_LIBRARY_CHAT` شناسه یا یوزرنیم کانال کتابخانه (اختیاری)
- `RIT_BOT_LIBRARY_FILE` مسیر فایل JSON کتابخانه (پیش فرض `data/rit_bot_library.json`)
- `RIT_BOT_ARCHIVE_CHANNELS` کانال های اضافه آرشیو، جدا شده با کاما
- `RIT_BOT_ARCHIVE_EXTRA` فایل JSON پست های اضافه (اختیاری)
- `RIT_BOT_INDEX_FILE` مسیر فایل ایندکس (پیش فرض `data/rit_bot_index.json`)
- `RIT_BOT_GROUPS_FILE` مسیر فایل تنظیمات گروه ها (پیش فرض `data/groups.json`)
- `RIT_BOT_INDEX=0` خاموش کردن ایندکس روی دیسک (خواندن زنده)
- `RIT_SYNC_URL` آدرس کامل مثل `https://ritrohub.ir/api/bot/sync`
- `RIT_SYNC_KEY` کلید همگام سازی از پنل مالک
- `RIT_SYNC_INTERVAL` فاصله همگام سازی به ثانیه (پیش فرض 300، حداقل 30)
- `RIT_SYNC_LISTINGS_FILE` مسیر کش فهرست سایت (پیش فرض کنار فایل کتابخانه)
- `SITE_BASE_URL` آدرس سایت (پیش فرض `https://ritrohub.ir`)
- `FRONTEND_DIR` اگر تنظیم شود، پوشه `data` زیر آن برای فایل های پیش فرض استفاده می شود

هیچ دیتابیسی لازم نیست. کانال های عمومی پیش فرض: RitroPeakArchive, Ritro_peak, Archatech_farsisaz, FarsiSazWorld, farsisazgap, NexusGamesIR, bazi_pars.

## اجرا

```bash
./target/release/ritro-bot-rs
```

گزینه ها:

```bash
./target/release/ritro-bot-rs --check
./target/release/ritro-bot-rs --once
./target/release/ritro-bot-rs --sync
./target/release/ritro-bot-rs --refresh-archive --archive-query "gta 6"
./target/release/ritro-bot-rs --insights
```

نکته: تلگرام دو پولر همزمان با یک توکن را نمی پذیرد (خطای 409). اگر ربات پایتونی روی سرور ایران خاموش است، این باینری تنها پولر باشد.

## گزارش استفاده (insights)

ربات هر پرسش ورودی را سبک و بدون شناسه ذخیره می کند: فقط نوع چت (`private`، `group` یا `supergroup`)، متن پرسش و نام بازی استخراج شده، اینکه پاسخ داده یا نه، اینکه نتیجه پیدا شده یا نه، نوع پاسخ و تعداد نتیجه را در یک JSON چرخشی در `data/insights.jsonl` می نویسد. هیچ آیدی کاربر، یوزرنیم یا آیدی چتی ذخیره نمی شود و ربات برای ثبت گزارش هیچ درخواستی به تلگرام نمی فرستد.

برای جلوگیری از شلوغی: پرسش یکسان در بازه یک دقیقه فقط یک بار ثبت می شود، هر دقیقه حداکثر ۶۰ رویداد و هر اجرا حداکثر ۳۰۰۰ رویداد پذیرفته می شود، متن به ۱۶۰ کاراکتر کوتاه می شود و فایل چرخشی است (حداکثر ۴۰۰۰ خط یا ۵۱۲ کیلوبایت؛ با عبور از سقف، خط های قدیمی تر حذف می شوند). اگر تلگرام FloodWait بدهد، ربات به اندازه `retry_after` صبر می کند و در این مدت پیامی نمی فرستد.

- مسیر فایل با `RIT_BOT_INSIGHTS_FILE` (پیش فرض `data/insights.jsonl`)
- خاموش کردن کامل ثبت با `RIT_BOT_INSIGHTS=0`

خواندن گزارش:

```bash
./target/release/ritro-bot-rs --insights
```

گزارش شامل پرسش های پرتکرار، پرسش های بی نتیجه، کلمات پرکننده، موارد مشکوک به پاسخ نامناسب (مثل پیام خصوصی نامفهوم، چت بی ربط یا پاسخ گروهی بدون نتیجه) و پیام های گروهی است که ربات درست بی جواب گذاشته. در GitHub Actions هم اجرای دستی workflow `ritro-bot` با `mode=insights` گزارش را در خلاصه اجرا می آورد و فایل `ritro-insights-<run_id>` به عنوان artifact آپلود می شود. فایل خام در گیت کامیت نمی شود و فقط در کش اکشن ها و artifact می ماند.

## اجرا با systemd

فایل `/etc/systemd/system/ritro-bot.service`:

```ini
[Unit]
Description=Ritro Telegram bot (Rust)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/ritro-bot-rs
EnvironmentFile=/opt/ritro-bot-rs/.env
ExecStart=/opt/ritro-bot-rs/ritro-bot-rs
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

سپس:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ritro-bot
journalctl -u ritro-bot -f
```

## مدیریت گروه

قابلیت های مدیریت گروه (حذف لینک و تبلیغ، ضد فوروارد، ضد اسپم، ضد ربات، حذف پیام های سیستمی، اخطار، قوانین، خوش آمدگویی و خداحافظی، فیلترها، قفل ها و دستورهای ادمین) در همین نسخه اضافه شده اند. تنظیمات هر گروه در یک فایل JSON سبک با پیش فرض `data/groups.json` یا متغیر `RIT_BOT_GROUPS_FILE` ذخیره می شود. راهنمای کامل دستورها و سقف ها در `README-RS-GROUP-FA.md` است.

## چه چیزی اینجا تست نشده

- در محیط ساخت این پروژه cargo و rustc و اینترنت نبود، پس کد فقط با بازخوانی نوشته و بررسی شده و کامپایل نشده است. اولین قدم روی سرور خودت `cargo build --release` است و اگر خطای کوچک کامپایل دیدی بفرست تا اصلاح شود.
- اتصال واقعی به تلگرام، t.me و r.jina.ai و همگام سازی با سایت اینجا تست نشده است.
- ارسال فایل مستقیم از لینک لیستینگ سایت فقط وقتی کار می کند که فایل از کتابخانه تلگرام یا همگام سازی آمده باشد؛ چون سرور خارجی دیتابیس ندارد، لینک صفحه لیستینگ برای ارسال فایل استفاده نمی شود.

## تفاوت های کوچک با نسخه پایتون

- کش حافظه ای normalize و transliterate حذف شده و فقط کش similarity نگه داشته شده است.
- ابزارهای تست تزریق fetch حذف شده اند و کد روی HTTP واقعی کار می کند.
- خواندن تنظیمات توکن از پنل (دیتابیس) وجود ندارد و فقط از محیط خوانده می شود.
