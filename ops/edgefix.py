import sys, os, json, traceback
from datetime import datetime, timezone
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from app.api import downloads as dl_api
from app.services import downloads as dl_svc
from app.services import steam_import, game_links
from sqlalchemy import func, text

out = {"started": datetime.now(timezone.utc).isoformat(), "errors": [], "games": {}, "changes": {}}
db = SessionLocal()
DL = M.DownloadListing

try:
    cols = [c.name for c in DL.__table__.columns]
    out["has_price_col"] = "price_toman" in cols
    actor = db.query(M.User).filter(func.lower(M.User.username) == "pally").first()
    if actor is None:
        actor = db.query(M.User).filter(M.User.role.in_(("owner", "admin"))).order_by(M.User.id.asc()).first()
    out["actor"] = getattr(actor, "username", None)

    def snap(r):
        return {
            "id": r.id, "title": r.title, "slug": r.slug, "status": r.status,
            "steam_appid": getattr(r, "steam_appid", None),
            "game_listing_id": getattr(r, "game_listing_id", None),
            "price_toman": getattr(r, "price_toman", None),
            "tags": list(r.tags or []),
            "summary": (r.summary or "")[:160],
            "description": (r.description or "")[:220],
            "images0": (r.images or [None])[0] if r.images else None,
        }

    before = {}
    for lid in (128, 129, 122, 130):
        r = db.get(DL, lid)
        before[str(lid)] = snap(r) if r else None
    out["before"] = before

    GAMES = [
        {
            "key": "007", "appid": 3768760, "title": "007 First Light",
            "genres": ["Action", "Adventure"],
            "companies": [{"name": "IO Interactive", "logo": ""}],
            "summary": "007 First Light یک بازی اکشن-ماجراجویی و جاسوسی از IO Interactive است که داستان آغازین جیمز باند، استخدام او در برنامهٔ تازه‌جان‌گرفتهٔ دوبل‌صفر و تلاشش برای افشای یک توطئهٔ بزرگ را روایت می‌کند.",
            "description": "007 First Light یک بازی اکشن-ماجراجویی و جاسوسی از استودیوی IO Interactive است. در این بازی جیمز باند جوان پس از یک اقدام قهرمانانه به برنامهٔ تازه‌جان‌گرفتهٔ دوبل‌صفر دعوت می‌شود و همراه مربی اکراه‌دارش گرین‌وی باید یک توطئهٔ بزرگ و کودتای قریب‌الوقوع را متوقف کند. بازی در ۲۶ مه ۲۰۲۶ برای رایانه‌های شخصی منتشر شده است.",
            "body": "007 First Light یک بازی اکشن-ماجراجویی و جاسوسی از استودیوی IO Interactive است. در این بازی جیمز باند جوان پس از یک اقدام قهرمانانه به برنامهٔ تازه‌جان‌گرفتهٔ دوبل‌صفر دعوت می‌شود و همراه مربی اکراه‌دارش گرین‌وی باید یک توطئهٔ بزرگ و کودتای قریب‌الوقوع را متوقف کند.\n\nسازنده و ناشر: IO Interactive\nتاریخ انتشار: 26 May 2026",
            "shots": [
                "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3768760/ef374e5e4ede8c71f32d455652bc00f2fa7c035e/ss_ef374e5e4ede8c71f32d455652bc00f2fa7c035e.1920x1080.jpg?t=1796919836",
                "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3768760/18787f52adabf0e5248548ed83562e6aac88f94d/ss_18787f52adabf0e5248548ed83562e6aac88f94d.1920x1080.jpg?t=1796919836",
                "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3768760/43c8cf3875cb6643ac7d8244e9fd39381609814a/ss_43c8cf3875cb6643ac7d8244e9fd39381609814a.1920x1080.jpg?t=1796919836",
                "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3768760/c1e68b9b3d1c55b9d62f4041c6fbfefe329a236c/ss_c1e68b9b3d1c55b9d62f4041c6fbfefe329a236c.1920x1080.jpg?t=1796919836",
                "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3768760/d076a739da6136dc4da2c48750eb6f780d4f826d/ss_d076a739da6136dc4da2c48750eb6f780d4f826d.1920x1080.jpg?t=1796919836",
            ],
        },
        {
            "key": "mafia", "appid": 1941540, "title": "Mafia: The Old Country",
            "genres": ["Action", "Adventure"],
            "companies": [{"name": "Hangar 13", "logo": ""}, {"name": "2K", "logo": ""}],
            "summary": "Mafia: The Old Country یک بازی اکشن-ماجراجویی و داستانی از Hangar 13 است که ریشه‌های جرایم سازمان‌یافته را در سیسیل اوایل قرن بیستم و در نقش انزو فاوارا روایت می‌کند.",
            "description": "Mafia: The Old Country بازی اکشن-ماجراجویی سوم‌شخص از استودیوی Hangar 13 و منتشرشده توسط 2K است. داستان آن در سیسیل اوایل قرن بیستم دنبال می‌شود؛ جایی که انزو فاوارا برای ساختن زندگی بهتر به خانوادهٔ جنایی توریسی می‌پیوندد و بهای وفاداری و افتخار را می‌پردازد. بازی در ۷ اوت ۲۰۲۵ منتشر شده است.",
            "body": "Mafia: The Old Country بازی اکشن-ماجراجویی سوم‌شخص از استودیوی Hangar 13 و منتشرشده توسط 2K است. داستان آن در سیسیل اوایل قرن بیستم دنبال می‌شود؛ جایی که انزو فاوارا برای ساختن زندگی بهتر به خانوادهٔ جنایی توریسی می‌پیوندد و بهای وفاداری و افتخار را می‌پردازد.\n\nسازنده: Hangar 13\nناشر: 2K\nتاریخ انتشار: 7 Aug 2025",
            "shots": [],
        },
        {
            "key": "ds2", "appid": 236430, "title": "DARK SOULS™ II",
            "genres": ["Action", "RPG"],
            "companies": [{"name": "FromSoftware", "logo": ""}, {"name": "BANDAI NAMCO Entertainment", "logo": ""}],
            "summary": "DARK SOULS II یک بازی نقش‌آفرینی اکشن از FromSoftware است؛ ادامهٔ دارک سولز در سرزمین درنگ‌لیک، با مبارزات سخت، باس‌های چالش‌برانگیز و کاوش تاریک.",
            "description": "DARK SOULS II بازی نقش‌آفرینی اکشن از استودیوی FromSoftware و منتشرشده توسط باندای نامکو است که در سال ۲۰۱۴ برای رایانه‌های شخصی منتشر شد. بازیکن در نقش یک انسان نفرین‌شده وارد سرزمین درنگ‌لیک می‌شود تا با شکست دادن پادشاهان باستانی، قدرت لازم برای شکستن چرخهٔ نفرین را به دست آورد. مبارزات دشوار، باس‌های متعدد، کاوش محیط‌های تیره و سیستم چندنفرهٔ خاص این سری از ویژگی‌های آن است.",
            "body": "DARK SOULS II بازی نقش‌آفرینی اکشن از استودیوی FromSoftware و منتشرشده توسط باندای نامکو است که در سال ۲۰۱۴ برای رایانه‌های شخصی منتشر شد. بازیکن در نقش یک انسان نفرین‌شده وارد سرزمین درنگ‌لیک می‌شود تا با شکست دادن پادشاهان باستانی، قدرت لازم برای شکستن چرخهٔ نفرین را به دست آورد.\n\nسازنده: FromSoftware\nناشر: BANDAI NAMCO Entertainment\nتاریخ انتشار: 25 Apr 2014",
            "shots": [],
        },
        {
            "key": "dst", "appid": 322330, "title": "Don't Starve Together",
            "genres": ["Action", "Adventure", "Indie", "RPG"],
            "companies": [{"name": "Klei Entertainment", "logo": ""}],
            "summary": "Don't Starve Together یک بازی بقا و ماجراجویی چندنفره از Klei Entertainment است که در دنیای تاریک و مرموز The Constant جریان دارد.",
            "description": "Don't Starve Together یک بازی بقا و ماجراجویی چندنفره از استودیوی Klei Entertainment است. در دنیای تاریک و مرموز The Constant باید منابع جمع کنید، ابزار و پناهگاه بسازید، از گرسنگی، سلامت و عقل خود مراقبت کنید و در برابر خطرهای هر فصل دوام بیاورید. بازی را می‌توان به‌تنهایی یا همراه دوستان تجربه کرد.",
            "body": "Don't Starve Together یک بازی بقا و ماجراجویی چندنفره از استودیوی Klei Entertainment است. در دنیای تاریک و مرموز The Constant باید منابع جمع کنید، ابزار و پناهگاه بسازید، از گرسنگی، سلامت و عقل خود مراقبت کنید و در برابر خطرهای هر فصل دوام بیاورید.\n\nسازنده: Klei Entertainment",
            "shots": [],
        },
    ]

    def find_game(appid):
        return (db.query(DL).filter(DL.kind == "game", DL.steam_appid == int(appid))
                .order_by(DL.id.asc()).first())

    def make_game(g):
        existing = find_game(g["appid"])
        if existing is not None:
            out["games"][g["key"]] = {"id": existing.id, "slug": existing.slug, "title": existing.title, "appid": g["appid"], "existing": True}
            return existing
        lk = {"ok": False}
        try:
            lk = steam_import.lookup(g["appid"])
        except Exception as e:
            out["errors"].append("lookup %s: %s" % (g["appid"], str(e)[:120]))
        shots = []
        if isinstance(lk, dict) and lk.get("ok"):
            shots = [u for u in (lk.get("screenshots") or []) if isinstance(u, str) and u.startswith("https://")][:5]
        if not shots:
            shots = list(g.get("shots") or [])[:5]
        cover = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/%d/library_600x900_2x.jpg" % int(g["appid"])
        images = [cover] + [s for s in shots if s != cover]
        gallery = [{"url": cover, "type": "image", "orientation": "portrait", "width": 1200, "height": 1800, "name": "", "thumbnail": "", "video_kind": ""}]
        for s in shots:
            if s == cover:
                continue
            gallery.append({"url": s, "type": "image", "orientation": "landscape", "width": 1920, "height": 1080, "name": "", "thumbnail": "", "video_kind": ""})
        raw = {
            "title": g["title"], "kind": "game", "summary": g["summary"],
            "description": g["description"], "body": g["body"],
            "source_site_name": "Steam",
            "source_site_url": "https://store.steampowered.com/app/%d/" % int(g["appid"]),
            "source_site_logo": "", "images": images, "gallery_media": gallery[:12],
            "requirements_min": ((lk.get("requirements_min") or "") if isinstance(lk, dict) else "")[:2000],
            "requirements_recommended": ((lk.get("requirements_recommended") or "") if isinstance(lk, dict) else "")[:2000],
            "companies": g.get("companies") or [], "download_parts": [],
            "archive_password": "", "tags": g.get("genres") or [],
            "contributor_name": "", "file_size_label": "", "file_format": "",
            "version": "", "video_url": "",
        }
        try:
            clean = dl_svc.validate_listing_payload(raw, require_parts=False)
            clean["steam_appid"] = int(g["appid"])
            row = dl_api._create_listing(db, None, actor, clean, status="approved", sources=[], clients=[], editions=[])
            out["games"][g["key"]] = {"id": row.id, "slug": row.slug, "title": row.title, "appid": g["appid"], "existing": False}
            return row
        except Exception as e:
            db.rollback()
            out["errors"].append("create %s: %s: %s" % (g["key"], type(e).__name__, str(e)[:200]))
            out["games"][g["key"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:200])}
            return None

    game_rows = {}
    for g in GAMES:
        game_rows[g["key"]] = make_game(g)
    db.commit()

    # 128 First Light
    r = db.get(DL, 128)
    if r:
        g = game_rows.get("007")
        if g is not None:
            r.game_listing_id = g.id
        r.steam_appid = 3768760
        r.title = "فارسی‌ساز 007 First Light"
        r.tags = [t for t in (r.tags or []) if str(t).strip() != "دوبله فارسی"]
        r.summary = "فارسی‌ساز بازی 007 First Light از ایواگیم؛ ترجمهٔ کامل منوها، زیرنویس‌ها و دیالوگ‌های داستانی بازی توسط تیم POORMAZ، هماهنگ با نسخهٔ v1.3.0."
        r.description = "فارسی‌ساز بازی 007 First Light یک ترجمهٔ کامل فارسی از ایواگیم است که تیم POORMAZ برای نسخهٔ رایانهٔ بازی تهیه کرده. این فارسی‌ساز منوها، تنظیمات، رابط کاربری، زیرنویس‌ها و دیالوگ‌های شاخه‌ای بازی را به فارسی برمی‌گرداند و برای آپدیت v1.3.0 هماهنگ شده است. نصب آن با فایل Setup مستقل و بدون نیاز به ابزار اضافه انجام می‌شود و امکان حذف ترجمه و بازگشت به فایل‌های اصلی بازی هم وجود دارد."
        r.body = r.description + "\n\nنسخه: v1.3.0\nحجم: 18 مگابایت\nفرمت: EXE\nسازنده: POORMAZ\nمنبع: ایواگیم — https://evagame.ir/007first-light-farsisaz-audir"
        if g is not None:
            cover = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3768760/library_600x900_2x.jpg"
            shots = list(next((x.get("shots") for x in GAMES if x["key"] == "007"), []) or [])
            r.images = [cover] + shots
            gal = [{"url": cover, "type": "image", "orientation": "portrait", "width": 1200, "height": 1800, "name": "", "thumbnail": "", "video_kind": ""}]
            for s in shots:
                gal.append({"url": s, "type": "image", "orientation": "landscape", "width": 1920, "height": 1080, "name": "", "thumbnail": "", "video_kind": ""})
            r.gallery_media = gal
        out["changes"]["128"] = "updated"
    else:
        out["errors"].append("missing 128")

    # 129 Mafia
    r = db.get(DL, 129)
    if r:
        g = game_rows.get("mafia")
        if g is not None:
            r.game_listing_id = g.id
        r.steam_appid = 1941540
        r.tags = [t for t in (r.tags or []) if str(t).strip() != "دوبله فارسی"]
        r.summary = "فارسی‌ساز بازی Mafia: The Old Country از ایواگیم؛ ترجمهٔ فارسی زیرنویس‌ها، منوها و متون بازی توسط تیم PersianLingo (نسخهٔ v1.7)."
        r.description = "فارسی‌ساز بازی Mafia: The Old Country ترجمه‌ای فارسی از تیم PersianLingo است که از سوی ایواگیم ارائه شده. این فارسی‌ساز زیرنویس‌ها، نامه‌ها و یادداشت‌ها، آموزش‌ها، منوها و رابط کاربری بازی را پوشش می‌دهد و برای آخرین نسخهٔ بازی (v1.7) هماهنگ است. داستان بازی در سیسیل اوایل قرن بیستم و در نقش انزو فاوارا روایت می‌شود."
        r.body = r.description + "\n\nنسخه: v1.7\nحجم: 17 مگابایت\nفرمت: ZIP\nسازنده: PersianLingo\nمنبع: ایواگیم — https://evagame.ir/mafia-the-old-country-farsisaz-rownr"
        out["changes"]["129"] = "updated"
    else:
        out["errors"].append("missing 129")

    # 122 Dark Souls II — ensure text is DS2 (overwrite only if still DS1 or junk)
    r = db.get(DL, 122)
    if r:
        g = game_rows.get("ds2")
        if g is not None:
            r.game_listing_id = g.id
        r.steam_appid = 236430
        blob = ((r.summary or "") + " " + (r.description or "")).lower()
        bad = ("لوردِران" in blob or "dark souls 1" in blob or "ارواح تاریک 1" in blob or "ارواح تاریک ۱" in blob or "لوردِرَان" in blob)
        if bad:
            r.summary = "DARK SOULS II یک بازی نقش‌آفرینی اکشن از FromSoftware است؛ ادامهٔ دارک سولز در سرزمین درنگ‌لیک، با مبارزات سخت، باس‌های چالش‌برانگیز و کاوش تاریک."
            r.description = "DARK SOULS II بازی نقش‌آفرینی اکشن از استودیوی FromSoftware و منتشرشده توسط باندای نامکو است که در سال ۲۰۱۴ برای رایانه‌های شخصی منتشر شد. بازیکن در نقش یک انسان نفرین‌شده وارد سرزمین درنگ‌لیک می‌شود تا با شکست دادن پادشاهان باستانی، قدرت لازم برای شکستن چرخهٔ نفرین را به دست آورد. مبارزات دشوار، باس‌های متعدد، کاوش محیط‌های تیره و سیستم چندنفرهٔ خاص این سری از ویژگی‌های آن است."
            r.body = r.description + "\n\nمنبع: فارسی پلی — https://farsiplaysub.ir/dark-souls-2/"
            out["changes"]["122"] = "rewritten"
        else:
            out["changes"]["122"] = "text already DS2 (kept)"
            # still normalize junk if any obvious menu junk
            if "جدیدترین مطالب" in (r.description or ""):
                r.summary = "DARK SOULS II یک بازی نقش‌آفرینی اکشن از FromSoftware است؛ ادامهٔ دارک سولز در سرزمین درنگ‌لیک، با مبارزات سخت، باس‌های چالش‌برانگیز و کاوش تاریک."
                r.description = "DARK SOULS II بازی نقش‌آفرینی اکشن از استودیوی FromSoftware و منتشرشده توسط باندای نامکو است که در سال ۲۰۱۴ برای رایانه‌های شخصی منتشر شد. بازیکن در نقش یک انسان نفرین‌شده وارد سرزمین درنگ‌لیک می‌شود تا با شکست دادن پادشاهان باستانی، قدرت لازم برای شکستن چرخهٔ نفرین را به دست آورد."
                r.body = r.description + "\n\nمنبع: فارسی پلی — https://farsiplaysub.ir/dark-souls-2/"
                out["changes"]["122"] = "rewritten (menu junk)"
    else:
        out["errors"].append("missing 122")

    # 130 Don't Starve Together — price + link game
    r = db.get(DL, 130)
    if r:
        g = game_rows.get("dst")
        if g is not None:
            r.game_listing_id = g.id
        r.steam_appid = 322330
        if "price_toman" in cols:
            r.price_toman = 120000
        out["changes"]["130"] = "price=120000, game linked"
    else:
        out["errors"].append("missing 130")

    db.commit()

    after = {}
    for lid in (128, 129, 122, 130):
        r = db.get(DL, lid)
        if not r:
            continue
        s = snap(r)
        rg = None
        try:
            g = game_links.game_for(db, r)
            if g is not None:
                rg = {"id": g.id, "title": g.title, "slug": g.slug, "steam_appid": g.steam_appid}
        except Exception as e:
            rg = {"error": str(e)[:120]}
        s["related_game"] = rg
        after[str(lid)] = s
    out["after"] = after
    out["games_detail"] = {}
    for k, g in game_rows.items():
        if g is not None:
            out["games_detail"][k] = {"id": g.id, "slug": g.slug, "title": g.title, "status": g.status, "steam_appid": g.steam_appid,
                                       "tags": list(g.tags or []), "summary": (g.summary or "")[:120], "cover": (g.images or [None])[0], "parts": len(g.download_parts or [])}
    # counts
    counts = {}
    for st, kd, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
        counts.setdefault(str(st), {})[str(kd)] = int(n)
    out["counts"] = counts
except Exception as e:
    db.rollback()
    out["errors"].append(traceback.format_exc()[-1500:])
finally:
    db.close()

print("EDGEFIX " + json.dumps(out, ensure_ascii=False, default=str))
