# تسک ۹ برای Rtx2222 — ۲۴ دسامبر ۲۰۲۶

- بعد از ست‌شدن `EOS_SERVICE_TOKEN` و migration روی سرور، سرویس EOS را end-to-end تست کن: `GET https://ritrohub.ir/api/launcher/service/players` با هدر `X-Service-Token` (باید 200)، بدون توکن (401/503)، و بقیهٔ endpointها (`players/{public_id}`, `friends`, `parties`, `presence`).
- اگر توکن را ندارید از مالک بگیرید؛ آن را در فایل یا لاگ عمومی نگذارید.
- نتیجه را در `docs/feedback/pals-rtx-eos-test.md` بنویس (و اگر خطایی بود، متن پاسخ/کد HTTP).
