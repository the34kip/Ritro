"""Audit approved localization/mod listings for live download parts.

Modes via arg json: scan (default), sources, probe (ids: raw html snippets).
"""
import sys, os, json, base64, zlib, re, gzip
import urllib.request, urllib.error, urllib.parse, socket, ssl
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, "/app")
socket.setdefaulttimeout(15)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
GOOD_HOSTS = ("mediafire.com/file/", "uploadkon.ir/uploads/", "daramet.com/", "drive.google.com", "mega.nz", "github.com/", ".dlget.ir/", ".dlhas.ir/", ".thesuperboffers.com/", ".mehrfile.com/")
FILE_RE = re.compile(r"\.(rar|zip|7z|exe|apk|iso|bin|tar|gz|part\d+\.rar)(?:$|[?#])", re.I)


def arg():
    raw = os.environ.get("OPS_ARG_B64") or ""
    if not raw:
        return {}
    try:
        return json.loads(base64.b64decode(raw).decode("utf-8"))
    except Exception:
        return {}


def out(obj):
    s = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    print("B6ZIP:" + base64.b64encode(zlib.compress(s, 9)).decode("ascii"))


def parts_of(row, editions):
    parts = []
    for p in (row.download_parts or []):
        if isinstance(p, dict) and str(p.get("url") or "").strip():
            parts.append({"src": "listing", "label": str(p.get("label") or ""), "url": str(p.get("url") or "").strip()})
    for ed in editions:
        for p in (ed.download_parts or []):
            if isinstance(p, dict) and str(p.get("url") or "").strip():
                parts.append({"src": "edition:%s" % ed.id, "label": str(p.get("label") or ""), "url": str(p.get("url") or "").strip()})
    return parts


def is_good_part(url, source_url=""):
    u = (url or "").strip()
    if not u:
        return False
    low = u.lower()
    if FILE_RE.search(urllib.parse.urlsplit(low).path or low):
        return True
    if any(h in low for h in GOOD_HOSTS):
        return True
    return False


def check_url(url):
    res = {"url": url, "status": 0, "final": "", "err": "", "ct": "", "method": ""}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    headers = {"User-Agent": UA, "Accept": "*/*"}
    last = ""
    for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        try:
            req = urllib.request.Request(url, method=method, headers={**headers, **extra})
            with urllib.request.urlopen(req, timeout=12, context=ctx) as r:
                res["status"] = int(getattr(r, "status", 200) or 200)
                res["final"] = r.geturl() or url
                res["ct"] = (r.headers.get("Content-Type") or "")[:80]
                res["method"] = method
                res["err"] = ""
                try:
                    r.read(64)
                except Exception:
                    pass
                return res
        except urllib.error.HTTPError as e:
            res["status"] = int(e.code or 0)
            res["final"] = getattr(e, "url", "") or url
            last = "HTTP %s" % e.code
            if method == "HEAD" and e.code in (400, 403, 405, 501):
                continue
            break
        except Exception as e:
            last = type(e).__name__ + ": " + str(e)[:160]
            continue
    res["err"] = last
    return res


class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors = []
        self._cur = None
        self._buf = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        d = {k.lower(): (v or "") for k, v in attrs}
        if tag == "a":
            self._cur = d
            self._buf = []
        elif tag == "title":
            self._in_title = True

    def handle_data(self, data):
        if self._cur is not None:
            self._buf.append(data)
        if self._in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "a" and self._cur is not None:
            txt = " ".join("".join(self._buf).split())[:140]
            self.anchors.append({"href": self._cur.get("href", ""), "text": txt,
                                 "title": self._cur.get("title", ""), "cls": self._cur.get("class", "")[:60],
                                 "dl": self._cur.get("download", "")})
            self._cur = None
            self._buf = []
        elif tag == "title":
            self._in_title = False


def fetch_page(url, limit=1500000):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    headers = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
               "Accept-Language": "fa,en;q=0.8"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        raw = r.read(limit)
        if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        ct = (r.headers.get("Content-Type") or "")
        enc = "utf-8"
        m = re.search(r"charset=([\w-]+)", ct, re.I)
        if m:
            enc = m.group(1)
        try:
            html = raw.decode(enc, "replace")
        except Exception:
            html = raw.decode("utf-8", "replace")
        # fix mojibake windows-1256 pages decoded wrongly: leave as is
        return {"status": int(getattr(r, "status", 200) or 200), "final": r.geturl() or url, "html": html}


def strip_tags(s):
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&")
    return " ".join(s.split())


def main():
    from app.db.session import SessionLocal
    from app import models as M
    from sqlalchemy import func
    a = arg()
    mode = a.get("mode", "scan")
    db = SessionLocal()
    res = {"mode": mode}
    try:
        DL = M.DownloadListing
        ED = M.ListingEdition
        approved = db.query(DL).filter(DL.status == "approved", DL.kind.in_(("localization", "mod"))).order_by(DL.id).all()
        editions_by = {}
        for r in approved:
            for ed in db.query(ED).filter(ED.listing_id == r.id).all():
                editions_by.setdefault(r.id, []).append(ed)
        if mode == "probe":
            ids = a.get("ids") or []
            rows = [r for r in approved if r.id in ids]
            items = []
            for r in rows:
                ps = parts_of(r, editions_by.get(r.id, []))
                info = {"id": r.id, "title": r.title, "kind": r.kind, "source": r.source_site_name,
                        "source_url": r.source_site_url, "parts": ps, "pages": []}
                urls = [r.source_site_url]
                for extra in (a.get("extra") or {}).get(str(r.id), []) or []:
                    urls.append(extra)
                for su in urls:
                    su = (su or "").strip()
                    if not su.startswith("http"):
                        continue
                    try:
                        pg = fetch_page(su)
                        html = pg["html"]
                        ap = AnchorParser()
                        try:
                            ap.feed(html)
                        except Exception:
                            pass
                        anchors = []
                        seen = set()
                        for an in ap.anchors:
                            href = (an.get("href") or "").strip()
                            if not href or href.startswith("#") or href.startswith("javascript:"):
                                continue
                            full = urllib.parse.urljoin(pg["final"], href)
                            if full in seen or full.startswith("mailto:") or full.startswith("tel:"):
                                continue
                            seen.add(full)
                            anchors.append({"href": full[:300], "text": (an.get("text") or "")[:80], "dl": bool(an.get("dl"))})
                        # download urls in raw html
                        raw_urls = []
                        for m in re.finditer(r"https?://[^\s\"'<>\\]+", html):
                            u = m.group(0).rstrip(".,);")
                            low = u.lower()
                            if (FILE_RE.search(urllib.parse.urlsplit(low).path or low) or any(h in low for h in GOOD_HOSTS)
                                    or "download" in low or "/dl" in low or "dl.php" in low or "dl.get" in low):
                                if u not in {x["href"] for x in anchors} and u not in raw_urls:
                                    raw_urls.append(u[:300])
                        text = strip_tags(html)
                        snippets = []
                        for m in re.finditer(r"(دانلود|دریافت|خرید|پرداخت|لینک)", text):
                            s = max(0, m.start() - 60)
                            sn = text[s:m.start() + 140]
                            if sn not in snippets:
                                snippets.append(sn)
                            if len(snippets) >= 12:
                                break
                        # form actions / buttons
                        forms = re.findall(r"<(?:form|button)[^>]+(?:action|onclick|data-href|data-url)=[\"']([^\"']+)[\"']", html, re.I)[:20]
                        # html around first 'دانلود فارسی' or 'farsisaz'
                        lenient = []
                        seenh = set()
                        for an in anchors:
                            href = an["href"]
                            txt = an["text"]
                            if any(k in href.lower() for k in (".rar", ".zip", ".7z", "download", "/dl", "dl.", "mediafire", "uploadkon", "daramet", "parsion", "farsisaz", "farsi")) or any(k in txt for k in ("دانلود", "دریافت", "فارسی", "خرید", "نصب")):
                                if href not in seenh:
                                    seenh.add(href)
                                    lenient.append(an)
                        info["pages"].append({"url": su, "final": pg["final"], "status": pg["status"],
                                             "title": ap.title.strip()[:100], "len": len(html),
                                             "anchors_count": len(anchors), "anchors": lenient[:45],
                                             "raw_urls": raw_urls[:25], "forms": forms,
                                             "snippets": snippets})
                    except Exception as e:
                        info["pages"].append({"url": su, "error": type(e).__name__ + ": " + str(e)[:200]})
                items.append(info)
            res["items"] = items
        elif mode == "sources":
            ids = a.get("ids")
            rows = [r for r in approved if (not ids or r.id in ids)]
            if ids is None:
                rows = [r for r in approved if not any(is_good_part(p["url"], r.source_site_url or "") for p in parts_of(r, editions_by.get(r.id, [])))]
            items = []
            def one(r):
                ps = parts_of(r, editions_by.get(r.id, []))
                info = {"id": r.id, "title": r.title, "kind": r.kind, "source": r.source_site_name,
                        "source_url": r.source_site_url, "body_len": len(r.body or ""), "parts": ps, "page": None}
                su = (r.source_site_url or "").strip()
                if not su.startswith("http"):
                    info["page"] = {"error": "no source url"}
                    return info
                try:
                    pg = fetch_page(su)
                    ap = AnchorParser()
                    try:
                        ap.feed(pg["html"])
                    except Exception:
                        pass
                    anchors = []
                    seen = set()
                    for an in ap.anchors:
                        href = (an.get("href") or "").strip()
                        if not href or href.startswith("#") or href.startswith("javascript:"):
                            continue
                        full = urllib.parse.urljoin(pg["final"], href)
                        low = full.lower()
                        txt = an.get("text") or ""
                        if full in seen:
                            continue
                        if bool(FILE_RE.search(urllib.parse.urlsplit(low).path or low) or any(h in low for h in GOOD_HOSTS)
                                or "download" in low or "dl." in low or "/dl/" in low or "دانلود" in txt or "دریافت" in txt or an.get("dl")):
                            seen.add(full)
                            anchors.append({"href": full[:300], "text": txt[:100], "dl": bool(an.get("dl"))})
                    info["page"] = {"status": pg["status"], "final": pg["final"], "title": ap.title.strip()[:120],
                                    "len": len(pg["html"]), "anchors": anchors[:40]}
                except Exception as e:
                    info["page"] = {"error": type(e).__name__ + ": " + str(e)[:200]}
                return info
            with ThreadPoolExecutor(max_workers=8) as ex:
                futs = {ex.submit(one, r): r.id for r in rows}
                for f in as_completed(futs):
                    items.append(f.result())
            items.sort(key=lambda x: x.get("id", 0))
            res["items"] = items
            res["count"] = len(items)
        else:
            suspicious = []
            for r in approved:
                ps = parts_of(r, editions_by.get(r.id, []))
                if not ps:
                    suspicious.append({"id": r.id, "title": r.title, "why": "no_parts"})
                elif not any(is_good_part(p["url"], r.source_site_url or "") for p in ps):
                    suspicious.append({"id": r.id, "title": r.title, "why": "page_only", "parts": ps})
            res["approved_lm_total"] = len(approved)
            res["suspicious_count"] = len(suspicious)
            res["suspicious"] = suspicious
            res["counts"] = {}
            for st, kind, n in db.query(DL.status, DL.kind, func.count(DL.id)).group_by(DL.status, DL.kind).all():
                res["counts"].setdefault(str(st), {})[str(kind)] = int(n)
            res["pending_total"] = int(db.query(func.count(DL.id)).filter(DL.status == "pending").scalar() or 0)
            res["pending_telegram"] = int(db.query(func.count(DL.id)).filter(DL.status == "pending", DL.source_site_url.ilike("%t.me/%")).scalar() or 0)
    except Exception:
        import traceback
        res["error"] = traceback.format_exc()[-2500:]
    finally:
        try:
            db.close()
        except Exception:
            pass
    out(res)
    print(json.dumps({k: v for k, v in res.items() if k not in ("items", "suspicious")}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
