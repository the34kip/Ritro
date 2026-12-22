import sys, os, json, re, ssl, urllib.request, urllib.error
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from sqlalchemy import func, text

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

def probe(u):
    res = {"url": u, "status": 0, "final": "", "ct": "", "err": ""}
    last = ""
    for m, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-1023"})):
        try:
            req = urllib.request.Request(u, method=m, headers={"User-Agent": UA, "Accept": "*/*", **extra})
            with urllib.request.urlopen(req, timeout=12, context=CTX) as r:
                res["status"] = int(getattr(r, "status", 200) or 200)
                res["final"] = r.geturl() or u
                res["ct"] = (r.headers.get("Content-Type") or "")[:60]
                try: r.read(64)
                except Exception: pass
                res["err"] = ""
                return res
        except urllib.error.HTTPError as e:
            res["status"] = int(e.code or 0); res["final"] = getattr(e, "url", "") or u; last = "HTTP %s" % e.code
            if m == "HEAD" and e.code in (400, 403, 405, 501): continue
            break
        except Exception as e:
            last = type(e).__name__ + ": " + str(e)[:160]
    res["err"] = last
    return res

def fetch(u, limit=1500000):
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=20, context=CTX) as r:
        raw = r.read(limit)
        try: return raw.decode("utf-8", "replace")
        except Exception: return raw.decode("latin-1", "replace")

def cands(html, host_hint=""):
    out = []
    for m in re.finditer(r"https?://[^\s\"'<>\\)]+?\.(?:exe|zip|rar|7z|apk)(?:\?[^\s\"'<>\\)]*)?", html, re.I):
        u = m.group(0).rstrip(".,;")
        if u not in out: out.append(u)
    return out[:40]

db = SessionLocal()
DL = M.DownloadListing
report = {"probes": {}, "changes": {}, "raw": {}, "errors": []}

try:
    # candidate direct links
    f128 = [
        ("نسخه v1.3.0", "https://dl2.evagame.ir/Game/PC/Farsisaz/Poormaz_007_First_Light_Setup_1.7.5_Vazirmatn.exe"),
        ("نسخه v1.2.2", "https://dl2.evagame.ir/Game/PC/Farsisaz/Poormaz_007_First_Light_Setup_v1.6.0.exe"),
        ("نسخه v1.1.1", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/Poormaz_007_First_Light_Setup_v1.5.0.exe"),
        ("نسخه v1.1.0", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/Poormaz_007_First_Light_Setup_v1.3.5.exe"),
        ("نسخه v1.0.6", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/007_First_Light_Farsi_Setup_v1.0.6.exe"),
        ("نسخه v1.0-v1.0.1", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/007First-Light/007_First_Light_Farsi_v1.01.exe"),
        ("نسخه v1.0.2-v1.0.3", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/007First-Light/007_First_Light_Farsi_Setupv1.0.2-v1.0.3.exe"),
        ("نسخه v1.0.4-v1.0.5", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/007First-Light/007_First_Light_Farsi_Setupv1.0.4-5.exe"),
    ]
    direct = {
        125: [("مگ بازی: دانلود با لینک مستقیم – نسخه فارسی", "https://dl.magmovie.ir/Pc/strategies/Command.and.Conquer.Generals.Farsi_MagBazi.ir.rar")],
        128: f128,
        129: [("ایواگیم: دانلود مستقیم فارسی‌ساز رایگان (PersianLingo v1.7)", "https://s20.mehrfile.com/Sites/Gameten/Games/Farsisaz/FarsiSaz.Mafia.The.Old.Country.v1.7-PersianLingo.zip")],
        139: [("مگ بازی: دانلود Stronghold Crusader 1 – دوبله فارسی", "https://dl.magmovie.ir/Pc/strategies/Stronghold.Crusader.1.Farsi_www.MaGBazi.ir.rar")],
    }
    for lid, pairs in direct.items():
        for label, u in pairs:
            report["probes"][u] = probe(u)

    # raw page probes: poormaz 124 (gated download?) and parsion 148 sample
    for key, u in (("124", "https://poormaz.com/tom-clancys-ghost-recon-breakpoint-persian-subtitle/"), ("148", "https://parsion.ir/6b28117b111cd4b44db5be79/")):
        try:
            html = fetch(u)
            cs = cands(html)
            dl_refs = []
            for m in re.finditer(r"(?:href|src|data-href|data-url|action)=[\"']([^\"']*(?:download|dl\.|/dl/|dl\.php|file)[^\"']*)[\"']", html, re.I):
                v = m.group(1)
                if v not in dl_refs: dl_refs.append(v[:300])
            report["raw"][key] = {"len": len(html), "file_urls": cs[:20], "dl_refs": dl_refs[:30]}
        except Exception as e:
            report["raw"][key] = {"error": type(e).__name__ + ": " + str(e)[:160]}

    def apply_parts(lid, parts, **fields):
        r = db.get(DL, lid)
        if not r:
            report["errors"].append("missing %s" % lid); return
        old = [p.get("url") for p in (r.download_parts or []) if isinstance(p, dict)]
        r.download_parts = [{"label": l, "url": u, "hosted": False} for l, u in parts]
        for k, v in fields.items():
            if hasattr(r, k): setattr(r, k, v)
        report["changes"][str(lid)] = {"old_parts": len(old), "new_parts": len(parts), "first": parts[0][1][:120], "status": r.status, **fields}

    # 125
    apply_parts(125, direct[125], archive_password="magbazi.ir", file_format="RAR", file_size_label="1 GB")
    # 128 — now points to the correct فارسی‌ساز page
    r = db.get(DL, 128)
    if r and (r.source_site_url or "").find("farsisaz") < 0:
        r.source_site_url = "https://evagame.ir/007first-light-farsisaz-audir"
        report["changes"]["128_source"] = r.source_site_url
    apply_parts(128, [(f"ایواگیم: دانلود فارسی‌ساز ({d})", u) for d, u in f128], version="v1.3.0", latest_version="v1.3.0", file_format="EXE", file_size_label="18 MB")
    # 129
    r = db.get(DL, 129)
    if r and (r.source_site_url or "").find("farsisaz") < 0:
        r.source_site_url = "https://evagame.ir/mafia-the-old-country-farsisaz-rownr"
        report["changes"]["129_source"] = r.source_site_url
    apply_parts(129, direct[129], version="v1.7", latest_version="v1.7", file_format="ZIP", file_size_label="17 MB")
    # 139
    apply_parts(139, direct[139], archive_password="magbazi.ir", file_format="RAR")

    # unpublish: p30day junk (140,141) and parsion launcher-only (148-161)
    unp = []
    for lid in [140, 141] + list(range(148, 162)):
        r = db.get(DL, lid)
        if not r: continue
        old = r.status
        r.status = "unpublished"
        unp.append({"id": lid, "from": old, "title": (r.title or "")[:50]})
    report["unpublished"] = unp

    # keep 126/127 (paid per owner 09:07); make sure parts point to the product page
    for lid, url, label in ((126, "https://persianlingo.ir/product/assassins-creed-iv-black-flag/", "پرشین لینگو: صفحه محصول (خرید)"),
                            (127, "https://parsiquest.ir/games/factorio", "پارسی کوئست: صفحه محصول (خرید)")):
        r = db.get(DL, lid)
        if r:
            r.download_parts = [{"label": label, "url": url, "hosted": False}]
            report["changes"][str(lid)] = {"status": r.status, "part": url, "price_toman": getattr(r, "price_toman", None)}

    db.commit()

    # counts after
    counts = {}
    for st, kind, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
        counts.setdefault(str(st), {})[str(kind)] = int(n)
    report["counts_after"] = counts
    col = db.execute(text("select count(*) from information_schema.columns where table_name='download_listings' and column_name='price_toman'")).scalar()
    report["price_col"] = bool(col)
    if col:
        report["prices_126_127"] = {str(i): getattr(db.get(DL, i), "price_toman", None) for i in (120, 122, 126, 127, 130)}
except Exception as e:
    db.rollback()
    import traceback
    report["errors"].append(traceback.format_exc()[-1500:])
finally:
    db.close()

print("LINKSFIX", json.dumps(report, ensure_ascii=False, default=str))
