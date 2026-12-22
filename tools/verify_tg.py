"""Runner-side verifier: check every pending Telegram post URL is a live post with a file or a link."""
import sys, json, re, html, time, urllib.request, urllib.parse, urllib.error
import concurrent.futures

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
POST_RE = re.compile(r"https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/(\d+)", re.I)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read().decode("utf-8", "replace")


def check(post_url):
    m = POST_RE.match(str(post_url or ""))
    if not m:
        return {"ok": False, "reason": "bad_url"}
    ch, pid = m.group(1), m.group(2)
    url = f"https://t.me/{ch}/{pid}?embed=1&mode=tme"
    last = "err"
    for attempt in range(2):
        try:
            st, body = fetch(url)
            if st != 200:
                return {"ok": False, "reason": f"http_{st}"}
            if "Post not found" in body or "tgme_widget_message_error" in body:
                return {"ok": False, "reason": "not_found"}
            if "tgme_widget_message" not in body:
                return {"ok": False, "reason": "no_message"}
            has_doc = ("tgme_widget_message_document" in body) or ("tgme_widget_message_document_wrap" in body)
            tm = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', body, re.S | re.I)
            text_html = tm.group(1) if tm else ""
            hrefs = [html.unescape(h) for h in re.findall(r'href="([^"]+)"', text_html)]
            hrefs += re.findall(r"https?://[^\s<>\"']+", text_html)
            links = []
            for h in hrefs:
                if not h.startswith("http"):
                    continue
                u = urllib.parse.urlparse(h)
                host = (u.netloc or "").lower()
                if host in ("t.me", "telegram.me", "www.t.me"):
                    parts = [p for p in u.path.split("/") if p]
                    if len(parts) == 0:
                        continue
                    if len(parts) == 1 and not u.query:
                        continue
                links.append(h)
            has_link = bool(links)
            ok = bool(has_doc or has_link)
            return {"ok": ok, "has_file": has_doc, "has_link": has_link,
                    "reason": ("" if ok else ("no_file_or_link" if text_html or has_doc else "no_text")),
                    "links": links[:3]}
        except urllib.error.HTTPError as e:
            return {"ok": False, "reason": f"http_{e.code}"}
        except Exception as e:
            last = type(e).__name__
            time.sleep(1.5)
    return {"ok": False, "reason": "net_" + last}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as fh:
        items = (json.load(fh) or {}).get("items") or []
    urls = []
    for it in items:
        u = it.get("post_url") or ""
        if u and u not in urls:
            urls.append(u)

    def worker(idx_url):
        idx, u = idx_url
        time.sleep(min(0.3 * (idx % 5), 1.2))
        return u, check(u)

    results = {}
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        for u, res in ex.map(worker, list(enumerate(urls))):
            results[u] = res
    summary = {"total": len(urls), "ok": sum(1 for v in results.values() if v.get("ok")),
               "bad": sum(1 for v in results.values() if not v.get("ok")),
               "reasons": {}, "took_s": round(time.time() - t0, 1),
               "ok_sample": [u for u, v in results.items() if v.get("ok")][:5],
               "bad_sample": [{"url": u, "reason": v.get("reason")} for u, v in results.items() if not v.get("ok")][:20]}
    for v in results.values():
        if not v.get("ok"):
            r = str(v.get("reason") or "?")
            summary["reasons"][r] = summary["reasons"].get(r, 0) + 1
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump({"results": results, "verified_at": int(time.time())}, fh, ensure_ascii=False)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
