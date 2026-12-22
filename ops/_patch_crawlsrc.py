import ast, base64, gzip, io, re

P = "ops/crawlsrc.py"
src = open(P, encoding="utf-8").read()
m = re.search(r'BLOB = \((.*?)\)\nexec', src, re.S)
assert m, "BLOB not found"
code = gzip.decompress(base64.b64decode("".join(re.findall(r'"([^"]+)"', m.group(1))))).decode("utf-8")

if "PARSION_HOSTS" not in code:
    anchor = 'DL_TEXT_RE = re.compile(r"(دانلود|دریافت|لینک|Download|\\bDL\\b|پارت|قسمت|نسخه|کرک|آپدیت|Update|Direct)", re.I)\n'
    assert anchor in code, "anchor 1"
    code = code.replace(anchor, anchor + 'PARSION_HOSTS = ("parsion.ir", "www.parsion.ir")\n', 1)

fn = '''def discover_parsion(base, max_posts):
    """parsion.ir games live at /<24 hex> pages; team listing pages are /tag/<24 hex>."""
    def same_host(u):
        return (urllib.parse.urlsplit(u).hostname or "").lower().replace("www.", "") == "parsion.ir"
    def is_product(u):
        path = (urllib.parse.urlsplit(u).path or "/").strip("/")
        return bool(re.fullmatch(r"[0-9a-f]{20,32}", path, re.I))
    r = http_get(base, timeout=10, limit=300000)
    if not r.get("ok"):
        return []
    html = r.get("raw", b"").decode("utf-8", "replace")
    anchors = anchors_from_html(html, r.get("url") or base)
    cand, seen, tag_pages = [], set(), []
    def add(url, text):
        key = url_norm(url)
        if key in seen:
            return
        seen.add(key)
        cand.append({"url": url, "title": (text or "").strip()[:110], "discover": True})
    for full, text in anchors:
        if not same_host(full):
            continue
        if is_product(full):
            add(full, text)
        elif "/tag/" in (urllib.parse.urlsplit(full).path or "") and full not in tag_pages and len(tag_pages) < 4:
            tag_pages.append(full)
    for t in tag_pages:
        if len(cand) >= max_posts * 2 or time.time() > DEADLINE:
            break
        rr = http_get(t, timeout=10, limit=300000)
        if not rr.get("ok"):
            continue
        for full, text in anchors_from_html(rr.get("raw", b"").decode("utf-8", "replace"), rr.get("url") or t):
            if same_host(full) and is_product(full):
                add(full, text)
                if len(cand) >= max_posts * 2:
                    break
    return cand[: max_posts * 2]


'''
if "def discover_parsion(" not in code:
    marker = "def discover_telegram(channel, max_posts):"
    assert marker in code, "anchor 2"
    code = code.replace(marker, fn + marker, 1)

if 'elif kind_hint == "localization":' not in code:
    old = '    if kind_hint == "mod":\n        kind = "mod" if (is_mod or not is_farsi) else "localization"\n    elif is_mod and not is_farsi:\n'
    new = '    if kind_hint == "mod":\n        kind = "mod" if (is_mod or not is_farsi) else "localization"\n    elif kind_hint == "localization":\n        kind = "localization"\n        is_farsi = True\n    elif is_mod and not is_farsi:\n'
    assert old in code, "anchor 3"
    code = code.replace(old, new, 1)

old2 = '    parts = choose_parts(post, src)\n    if not parts:\n        return "skip", "no_live_download"\n'
new2 = ('    parts = choose_parts(post, src)\n'
        '    if not parts and kind_hint == "localization":\n'
        '        parts = [{"label": f"{src[\'name\']}: صفحه فارسی‌ساز"[:60], "url": post["url"]}]\n'
        '    if not parts:\n        return "skip", "no_live_download"\n')
if "صفحه فارسی‌ساز" not in code:
    assert old2 in code, "anchor 4"
    code = code.replace(old2, new2, 1)

old3 = '            src = {"id": s.id, "name": s.name, "url": s.url}\n'
new3 = ('            src = {"id": s.id, "name": s.name, "url": s.url}\n'
        '            if host in PARSION_HOSTS:\n'
        '                src["kind_hint"] = "localization"\n'
        '                src["parsion"] = True\n')
if 'src["parsion"] = True' not in code:
    assert old3 in code, "anchor 5"
    code = code.replace(old3, new3, 1)

if 'wp = None if src.get("parsion") else discover_wp' not in code:
    old4 = '                    wp = discover_wp(s.url, max_per)\n'
    assert old4 in code, "anchor 6"
    code = code.replace(old4, '                    wp = None if src.get("parsion") else discover_wp(s.url, max_per)\n', 1)
    old5 = '                        generic = discover_generic(s.url, max_per, pf)\n'
    assert old5 in code, "anchor 7"
    code = code.replace(old5, '                        generic = (discover_parsion(s.url, max_per) if src.get("parsion")\n                                   else discover_generic(s.url, max_per, pf))\n', 1)

old6 = '                            tt = (parsed or {}).get("title") or g.get("title") or ""\n'
new6 = ('                            tt = ((g.get("title") if src.get("parsion") else "") or (parsed or {}).get("title")\n'
        '                                  or g.get("title") or "")\n')
if 'g.get("title") if src.get("parsion")' not in code:
    assert old6 in code, "anchor 8"
    code = code.replace(old6, new6, 1)


old7 = ('    parts = choose_parts(post, src)\n'
        '    if not parts and kind_hint == "localization":\n'
        '        parts = [{"label": f"{src[\'name\']}: صفحه فارسی‌ساز"[:60], "url": post["url"]}]\n'
        '    if not parts:\n        return "skip", "no_live_download"\n')
new7 = ('    if kind_hint == "localization":\n'
        '        parts = [{"label": f"{src[\'name\']}: صفحه فارسی‌ساز"[:60], "url": post["url"]}]\n'
        '    else:\n'
        '        parts = choose_parts(post, src)\n'
        '    if not parts:\n        return "skip", "no_live_download"\n')
if old7 in code:
    code = code.replace(old7, new7, 1)

ast.parse(code)
buf = io.BytesIO()
with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
    g.write(code.encode("utf-8"))
blob = base64.b64encode(buf.getvalue()).decode("ascii")
lines = [blob[i:i+100] for i in range(0, len(blob), 100)]
out = ('import gzip, base64\nBLOB = (\n' + '\n'.join('    "%s"' % l for l in lines) + '\n)\n'
       'exec(compile(gzip.decompress(base64.b64decode(BLOB)).decode("utf-8"), "crawlsrc_main.py", "exec"), {"__name__": "__main__"})\n')
open(P, "w", encoding="utf-8").write(out)
print("PATCH_OK", len(code), len(out))
