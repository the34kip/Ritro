# ریلیز ۸۲ - اصلاح بالا آمدن بک اند

- خطای ImportError برای SteamCrawlerSettings و SteamCrawlerRun: این دو مدل به app/models/__init__.py اضافه شدند تا از app.models قابل ایمپورت باشند.
- در app/services/webp_media.py نام ContentSubmission درست شد (قبلا Submission نوشته شده بود و در تبدیل دسته جمعی عکس ها خطا می داد).
