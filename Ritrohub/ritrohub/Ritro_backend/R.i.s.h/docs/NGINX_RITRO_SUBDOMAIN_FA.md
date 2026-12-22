# زیردامنه خالی ritro.ritrohub.ir - ریلیز ۸۷

این زیردامنه فعلا فقط یک صفحه جای خالی است: تصویر نشان پیکسلی سفید روی پس زمینه مشکی خالص، وسط صفحه و بدون هیچ متن یا لینک دیگری.

## ۱) DNS

- برای `ritro.ritrohub.ir` یک رکورد A با همان IP سرور اصلی `ritrohub.ir` بسازید. رکورد دیگری لازم نیست.

## ۲) فایل ها

- `static/ritro.html` در فرانت و `static/assets/ritro-tile.png` تصویر آن.
- روی سرور این دو را این طور بگذارید:
  ```
  /var/www/ritro-subdomain/ritro.html
  /var/www/ritro-subdomain/assets/ritro-tile.png
  ```

## ۳) کانفیگ nginx

- نمونه بلوک سرور در `docs/nginx-ritro.conf.example` است. آن را در `conf.d` بگذارید و بعد `nginx -t` و `nginx -s reload` بزنید.
- برای HTTPS با certbot می شود برای `ritro.ritrohub.ir` گواهی گرفت و همان بلوک را روی ۴۴۳ هم گذاشت.

## ۴) تست

- این کانفیگ در محیط ساخت واقعا اجرا و تست نشده چون سرور اینجا نیست. بعد از راه اندازی، باز کردن `https://ritro.ritrohub.ir` باید فقط تصویر را وسط صفحه مشکی نشان بدهد و مسیرهای دیگر ۴۰۴ باشند.
