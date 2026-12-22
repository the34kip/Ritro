import os, sys, re, json, base64, time, signal
from urllib.parse import urljoin
sys.path.insert(0, "/app")

IDS = [108, 114, 118, 137, 138, 143, 144, 145, 146, 147, 162]
DEFAULT_PW = "www.par30game.ir"
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
SIZE_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(gb|mb|گیگابایت|مگابایت|گیگ|مگ)")
TOTAL_RE = re.compile(r"حجم\s*فایل\s*ها\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(گیگابایت|مگابایت|GB|MB)")


def arg():
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def norm(s):
    s = str(s or "").translate(DIGITS)
    return s.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")


def size_token(text):
    t = norm(text)
    m = SIZE_RE.search(t)
    if not m:
        return ""
    unit = m.group(2).casefold()
    out = "GB" if unit in ("gb", "گیگابایت", "گیگ") else "MB"
    return "%s %s" % (m.group(1), out)


def size_mb(token):
    m = re.match(r"(\d+(?:\.\d+)?)\s*(GB|MB)$", str(token or ""))
    if not m:
        return 0.0
    v = float(m.group(1))
    return v * 1024.0 if m.group(2) == "GB" else v


def fmt_mb(mb):
    if mb <= 0:
        return ""
    if mb >= 1024:
        s = ("%.1f" % (mb / 1024.0)).rstrip("0").rstrip(".")
        return s + " GB"
    return "%d MB" % int(round(mb))


def url_base(u):
    return str(u or "").split("?")[0].split("#")[0]


def filename(u):
    return url_base(u).rsplit("/", 1)[-1]


def clean_header(raw):
    s = norm(raw)
    s = TOTAL_RE.sub(" ", s)
    s = SIZE_RE.sub(" ", s)
    s = re.sub(r"(?i)^\s*(?:Par30Games\s*[:：]?\s*)?(?:دانلود\s*)?", "", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—:|")
    return s


def ver_tuple(text):
    nums = re.findall(r"\d+(?:\.\d+)*", str(text or ""))
    if not nums:
        return ()
    try:
        return tuple(int(x) for x in nums[-1].split("."))
    except Exception:
        return ()


def fetch_raw(LI, url, wait=25):
    import threading
    box = {}

    def run():
        try:
            box["ok"] = LI.fetch_page(url, timeout=20)
        except Exception as exc:
            box["err"] = exc

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(wait)
    if t.is_alive():
        raise TimeoutError("fetch timeout")
    if "ok" in box:
        return box["ok"]
    raise RuntimeError("fetch failed: %s" % (box.get("err"),))


def parse_page(LI, url):
    raw, ctype, final = fetch_raw(LI, url)
    text = LI.decode_html(raw, ctype)
    root = LI._build_tree(text)
    raw_groups = []
    for tab in root.find_all(cls="buttondl-tab"):
        for content in tab.find_all(cls="tab-content"):
            for child in content.children:
                if getattr(child, "tag", None) != "div":
                    continue
                bolds = []
                for b in child.find_all("b"):
                    t = str(b.attrs.get("data-title") or "").strip() or b.text().strip()
                    if t:
                        bolds.append(t)
                header = " | ".join(dict.fromkeys(bolds)) if bolds else ""
                items = []
                seen = set()
                for a in child.find_all("a"):
                    href = str(a.attrs.get("href") or "").strip()
                    low = href.lower()
                    if not href:
                        continue
                    if not (any(x in low for x in (".rar", ".zip", ".7z", ".apk")) or "pgupgame" in low):
                        continue
                    full = urljoin(final or url, href) if not href.startswith("http") else href
                    base = url_base(full)
                    if base in seen:
                        continue
                    seen.add(base)
                    txt = a.text().strip()
                    items.append({"url": full, "text": txt[:160], "size": size_token(txt)})
                if not items:
                    continue
                full_text = norm(child.text())
                tm = TOTAL_RE.search(full_text)
                total = ""
                if tm:
                    unit = tm.group(2).casefold()
                    total = "%s %s" % (tm.group(1), "GB" if unit in ("gb", "گیگابایت", "گیگ") else "MB")
                raw_groups.append({"header": header, "total": total, "items": items,
                                   "sample": full_text[:120]})

    merged = []
    by_key = {}
    for rg in raw_groups:
        urls = [it["url"] for it in rg["items"]]
        header = rg["header"]
        info = " ".join([norm(header)] + [norm(it["text"]) for it in rg["items"]]
                        + [filename(u) for u in urls])
        crack = LI.detect_crack(info) or ""
        ver = LI.detect_version(info + " " + norm(header)) or ""
        header_l = norm(header).lower()
        backup = ("steam backup" in header_l or "steam.backup" in header_l
                  or "steambackup" in header_l or "بکاپ" in header_l)
        if not backup:
            for u in urls:
                n = filename(u).lower()
                if "steam.backup" in n or "steambackup" in n or "steam_backup" in n:
                    backup = True
                    break
        android = ("اندروید" in norm(header)) or any(".apk" in u.lower() or "android.pgupgame" in u.lower() for u in urls)
        key = (ver.casefold(), crack.casefold(), backup, android)
        if not ver and not crack:
            key = (clean_header(header).casefold() or ("h" + str(len(merged))), "", backup, android)
        if key in by_key:
            g = by_key[key]
            have = {url_base(it["url"]) for it in g["items"]}
            for it in rg["items"]:
                if url_base(it["url"]) not in have:
                    g["items"].append(it)
                    have.add(url_base(it["url"]))
            if not g["header"] and header:
                g["header"] = header
            if not g["total"] and rg["total"]:
                g["total"] = rg["total"]
            continue
        g = {"header": header, "total": rg["total"], "items": list(rg["items"]),
             "sample": rg["sample"], "ver": ver, "crack": crack,
             "backup": backup, "android": android, "order": len(merged)}
        by_key[key] = g
        merged.append(g)
    return merged


def build_plan(listing_id, game_title, old_urls, groups):
    old_bases = {url_base(u) for u in old_urls if u}
    plans = []
    new_bases = set()
    for g in groups:
        urls = [it["url"] for it in g["items"]]
        for u in urls:
            new_bases.add(url_base(u))
        parts = []
        for i, it in enumerate(g["items"], 1):
            parts.append({"label": "پارت %d" % i, "size": it.get("size") or "", "url": it["url"]})
        comp = sum(size_mb(it.get("size")) for it in g["items"] if it.get("size"))
        total = g.get("total") or ""
        if total and (comp <= 0 or abs(size_mb(total) - comp) / max(comp, 1.0) <= 0.05):
            size_label = total
        elif comp > 0:
            size_label = fmt_mb(comp)
        else:
            size_label = total
        if g["backup"]:
            title = ("بکاپ " + (game_title or "")).strip()
            ver_field = ""
        elif g["android"]:
            title = "نسخه اندروید"
            ver_field = g["ver"] or ""
        else:
            title = clean_header(g["header"])
            if not title or not re.search(r"[A-Za-z\u0600-\u06FF]", title):
                bits = [x for x in (g["ver"], g["crack"]) if x]
                title = " - ".join(dict.fromkeys(bits)) or "نسخه PC"
            ver_field = g["ver"] or g["crack"] or ""
        title = title[:60].strip()
        ver_field = ver_field[:40].strip()
        fmt = "APK" if any(".apk" in u.lower() for u in urls) else (
            "RAR" if any(".rar" in u.lower() for u in urls) else (
                "ZIP" if any(".zip" in u.lower() for u in urls) else ""))
        g["plan"] = {
            "kind": "edition",
            "platform": "android" if g["android"] else "pc",
            "title": title,
            "version": ver_field,
            "size_label": size_label[:40],
            "file_format": fmt,
            "notes": "",
            "download_parts": parts,
            "archive_password": DEFAULT_PW,
            "is_default": False,
        }
        plans.append(g["plan"])
    best_i = 0
    best_v = ()
    for i, g in enumerate(groups):
        keytxt = g.get("ver") or g["plan"]["title"]
        vt = ver_tuple(keytxt)
        if vt > best_v:
            best_v = vt
            best_i = i
    if plans:
        plans[best_i]["is_default"] = True
    default = plans[best_i] if plans else None
    return plans, default, len(old_bases & new_bases), len(old_bases - new_bases), len(new_bases - old_bases)


def listing_plan(LI, row):
    groups = parse_page(LI, row.source_site_url)
    old_urls = [p.get("url") for p in (row.download_parts or []) if isinstance(p, dict)]
    plans, default, overlap, missing, added = build_plan(row.id, row.title, old_urls, groups)
    return groups, plans, default, overlap, missing, added


def emit(tag, obj):
    print(tag + " " + json.dumps(obj, ensure_ascii=False, default=str), flush=True)


def _alarm(signum, frame):
    raise TimeoutError("listing timeout")


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from app.services import link_import as LI
    from app.services.editions import clean_edition
    db = SessionLocal()
    try:
        for lid in IDS:
            row = db.get(M.DownloadListing, lid)
            if not row:
                emit("APPLY", {"id": lid, "ok": False, "reason": "missing"})
                continue
            signal.signal(signal.SIGALRM, _alarm)
            signal.alarm(45)
            try:
                groups, plans, default, overlap, missing, added = listing_plan(LI, row)
                signal.alarm(0)
                if not plans or not default or overlap == 0:
                    emit("APPLY", {"id": lid, "ok": False, "reason": "no_overlap",
                                   "overlap": overlap, "page_groups": len(plans)})
                    continue
                cleaned = []
                for raw in plans:
                    clean = clean_edition(dict(raw))
                    clean.pop("id", None)
                    cleaned.append(clean)
                for e in db.query(M.ListingEdition).filter(M.ListingEdition.listing_id == lid).all():
                    db.delete(e)
                db.flush()
                for idx, clean in enumerate(cleaned):
                    db.add(M.ListingEdition(listing_id=lid, sort_order=idx, **clean))
                di = next(i for i, p in enumerate(plans) if p["is_default"])
                dclean = cleaned[di]
                row.version = (dclean["version"] or dclean["title"])[:40]
                row.latest_version = row.version
                row.download_parts = [{"label": p["label"], "size": p.get("size", ""),
                                       "url": p["url"]} for p in dclean["download_parts"]]
                if not (row.archive_password or "").strip():
                    row.archive_password = DEFAULT_PW
                db.commit()
                emit("APPLY", {"id": lid, "ok": True, "editions": len(cleaned),
                               "default": dclean["title"], "version": row.version,
                               "listing_parts": len(row.download_parts),
                               "titles": [c["title"] for c in cleaned],
                               "sizes": [c["size_label"] for c in cleaned]})
            except Exception as exc:
                signal.alarm(0)
                db.rollback()
                emit("APPLY", {"id": lid, "ok": False, "error": str(exc)})
    finally:
        db.close()
    print("APPLY_DONE", flush=True)


main()
