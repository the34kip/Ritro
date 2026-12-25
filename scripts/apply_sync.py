#!/usr/bin/env python3
"""RitroHub deploy prep: brand cache-bust (v4) + part-size patch + verification.

The one-time r113 source sync archive (sync/parts) was already merged into the repo tree
(commit d76b1eb). Re-applying it on every deploy used to overwrite newer edits and rebuild
the brand files from old alpha masks, so this script no longer rewrites whole files from
the archive.

What it does instead, idempotently on the checked-out repo (so the deploy workflow's
"Commit synced source back" step records it and the rsync ships it):

  * part-size patch (release 118) -> schema size, normalize_parts, download_gate public
                                part keeps size, api.ts, ListingPage.svelte, DownloadForm.svelte
  * static/sw.js             -> VERSION 'ritro-v8' and ?v=4 on the precached brand tiles
  * brand URLs (?v=4)        -> app.html, SiteHeader.svelte, SiteFooter.svelte,
                                manifest.webmanifest, api.ts, seo.ts, site_content.py
  * app.css                  -> object-fit: contain on the header/footer cat mark
  * verify                   -> key files exist and are non-empty, SteamHero has the hero
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "Ritrohub", "ritrohub")
FE = os.path.join(SITE, "RitroHUB.ir", "frontend")
BE = os.path.join(SITE, "Ritro_backend", "R.i.s.h")
V = "4"

BRAND_URL_RE = re.compile(
    r'(["\'])(/assets/brand/(?:ritrohub-cat|ritrohub-logo|website/ritrohub-tile-\d+)\.(?:png|webp))(?:\?v=\d+)?\1'
)


def bump_brand_urls(path):
    text = open(path, encoding="utf-8").read()
    new = BRAND_URL_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}?v={V}{m.group(1)}", text)
    if new != text:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


def edit(path, fn):
    text = open(path, encoding="utf-8").read()
    new = fn(text)
    if new != text:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


def bump_version(text):
    return re.sub(r"const VERSION = 'ritro-v\d+';", "const VERSION = 'ritro-v8';", text, count=1)


def core_fit(text):
    text = text.replace(
        ".brand-mark{width:32px;height:32px}",
        ".brand-mark{width:32px;height:32px;object-fit:contain}",
    )
    text = text.replace(
        ".footer-cat{width:36px;height:36px}",
        ".footer-cat{width:36px;height:36px;object-fit:contain}",
    )
    return text



# Release 118: per-part file size (part.size) across schema, service, public gate and UI.
# Applied idempotently on every deploy, same pattern as apply_paid.py; the deploy
# workflow commits the patched source back to main.
PARTS_SCHEMA = "Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/schemas/downloads.py"
PARTS_SVC = "Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/services/downloads.py"
PARTS_GATE = "Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/services/download_gate.py"
PARTS_APITS = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/api.ts"
PARTS_LPAGE = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte"
PARTS_DFORM = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/DownloadForm.svelte"


def apply_parts_size(root):
    changed = []

    def edit(rel, fn, name):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            print("VERIFY_FAIL: missing " + name, file=sys.stderr)
            sys.exit(1)
        text = open(p, encoding="utf-8").read()
        new = fn(text)
        if new != text:
            open(p, "w", encoding="utf-8").write(new)
            changed.append(name)

    def schema(t):
        if 'size: str = Field(default="", max_length=24)' in t:
            return t
        old = ('    label: str = Field(default="", max_length=60)\n'
               '    url: str = Field(min_length=1, max_length=1024)\n')
        new = ('    label: str = Field(default="", max_length=60)\n'
               '    # Release 118: per-part file size, shown next to the part label («پارت 1 · 2 GB»).\n'
               '    size: str = Field(default="", max_length=24)\n'
               '    url: str = Field(min_length=1, max_length=1024)\n')
        if old not in t:
            raise SystemExit("schema anchor missing")
        return t.replace(old, new, 1)

    def svc(t):
        old = ('        label = clean_text(raw_label, field="download_parts", min_length=1, max_length=60)\n'
               '        out.append({"label": label, "url": validate_part_url(url, field="download_parts")})\n')
        if 'part["size"] = size_text' in t:
            return t
        new = ('        label = clean_text(raw_label, field="download_parts", min_length=1, max_length=60)\n'
               '        part = {"label": label, "url": validate_part_url(url, field="download_parts")}\n'
               '        # Release 118: the part\'s own size («2 GB», «806 MB») stays a separate field,\n'
               '        # never mixed into the label; empty keeps the old two-field shape.\n'
               '        size_raw = item.get("size", item.get("size_label", ""))\n'
               '        if size_raw not in (None, ""):\n'
               '            try:\n'
               '                size_text = clean_text(str(size_raw), field="download_parts", max_length=24)\n'
               '            except DownloadValidationError:\n'
               '                size_text = ""\n'
               '            if size_text:\n'
               '                part["size"] = size_text\n'
               '        out.append(part)\n')
        if old not in t:
            raise SystemExit("svc anchor missing")
        return t.replace(old, new, 1)

    def gate(t):
        if 'out["size"] = size[:24]' in t:
            return t
        old = ('    url = str(part.get("url") or "").strip()\n'
               '    label = str(part.get("label") or "")\n'
               '    if url and is_hosted(url):\n'
               '        return {"label": label, "url": "", "hosted": True}\n'
               '    return {"label": label, "url": url, "hosted": False}\n')
        new = ('    url = str(part.get("url") or "").strip()\n'
               '    label = str(part.get("label") or "")\n'
               '    size = str(part.get("size") or "").strip()\n'
               '    if url and is_hosted(url):\n'
               '        out = {"label": label, "url": "", "hosted": True}\n'
               '    else:\n'
               '        out = {"label": label, "url": url, "hosted": False}\n'
               '    # Release 118: keep the part\'s own size in the public payload too.\n'
               '    if size:\n'
               '        out["size"] = size[:24]\n'
               '    return out\n')
        if old not in t:
            raise SystemExit("gate anchor missing")
        return t.replace(old, new, 1)

    def apits(t):
        old = '  download_parts: { label: string; url: string; hosted?: boolean }[]; parts_count?: number;'
        new = '  download_parts: { label: string; size?: string; url: string; hosted?: boolean }[]; parts_count?: number;'
        if old not in t:
            if new in t:
                return t
            raise SystemExit("apits anchor missing")
        return t.replace(old, new, 1)

    def lpage(t):
        old_span = '<span class="part-label">{part.label || `پارت ${index + 1}`}</span>'
        new_span = ('<span class="part-name"><span class="part-label">{part.label || `پارت ${index + 1}`}</span>'
                    '{#if part.size}<span class="part-size">{part.size}</span>{/if}</span>')
        if 'class="part-name"' not in t:
            if old_span not in t:
                raise SystemExit("lpage span anchor missing")
            t = t.replace(old_span, new_span)
        if '.part-size{' not in t:
            old_css = '.part-label{font-size:var(--fs-meta);color:var(--ink);min-width:0;overflow-wrap:anywhere}'
            new_css = (old_css + '\n'
                       '.part-name{display:inline-flex;align-items:baseline;flex-wrap:wrap;gap:2px 8px;min-width:0}\n'
                       '.part-size{font-size:var(--fs-cap);color:var(--w-56);white-space:nowrap;font-variant-numeric:tabular-nums}')
            if old_css not in t:
                raise SystemExit("lpage css anchor missing")
            t = t.replace(old_css, new_css, 1)
        return t

    def dform(t):
        if 'type Part = { label: string; url: string };' in t:
            t = t.replace('type Part = { label: string; url: string };',
                          'type Part = { label: string; size: string; url: string };', 1)
        old_map = "initial?.download_parts?.length ? initial.download_parts.map((p: any) => ({ label: p.label ?? '', url: p.url ?? '' })) : [{ label: 'پارت ۱', url: '' }]"
        new_map = "initial?.download_parts?.length ? initial.download_parts.map((p: any) => ({ label: p.label ?? '', size: p.size ?? '', url: p.url ?? '' })) : [{ label: 'پارت ۱', size: '', url: '' }]"
        if old_map in t:
            t = t.replace(old_map, new_map, 1)
        elif new_map not in t:
            raise SystemExit("dform default map anchor missing")
        old_edmap = "? row.download_parts.map((p: any) => ({ label: p.label ?? '', url: p.url ?? '' }))"
        new_edmap = "? row.download_parts.map((p: any) => ({ label: p.label ?? '', size: p.size ?? '', url: p.url ?? '' }))"
        if old_edmap in t:
            t = t.replace(old_edmap, new_edmap, 1)
        elif new_edmap not in t:
            raise SystemExit("dform edition map anchor missing")
        old_eddef = ": [{ label: 'پارت ۱', url: '' }]\n  })));"
        new_eddef = ": [{ label: 'پارت ۱', size: '', url: '' }]\n  })));"
        if old_eddef in t:
            t = t.replace(old_eddef, new_eddef, 1)
        elif new_eddef not in t:
            raise SystemExit("dform edition default anchor missing")
        old_add = "function addPart() { parts = [...parts, { label: `پارت ${parts.length + 1}`, url: '' }]; }"
        new_add = "function addPart() { parts = [...parts, { label: `پارت ${parts.length + 1}`, size: '', url: '' }]; }"
        if old_add in t:
            t = t.replace(old_add, new_add, 1)
        elif new_add not in t:
            raise SystemExit("dform addPart anchor missing")
        old_ednew = "parts: [{ label: 'پارت ۱', url: '' }]"
        new_ednew = "parts: [{ label: 'پارت ۱', size: '', url: '' }]"
        if old_ednew in t:
            t = t.replace(old_ednew, new_ednew, 1)
        elif new_ednew not in t:
            raise SystemExit("dform addEdition anchor missing")
        old_addp = "row.parts = [...row.parts, { label: `پارت ${row.parts.length + 1}`, url: '' }];"
        new_addp = "row.parts = [...row.parts, { label: `پارت ${row.parts.length + 1}`, size: '', url: '' }];"
        if old_addp in t:
            t = t.replace(old_addp, new_addp, 1)
        elif new_addp not in t:
            raise SystemExit("dform addEditionPart anchor missing")
        old_pay = "download_parts: parts.filter((p) => p.url.trim()).map((part, i) => ({ label: part.label.trim() || `پارت ${i + 1}`, url: part.url.trim() })),"
        new_pay = "download_parts: parts.filter((p) => p.url.trim()).map((part, i) => ({ label: part.label.trim() || `پارت ${i + 1}`, size: (part.size ?? '').trim(), url: part.url.trim() })),"
        if old_pay in t:
            t = t.replace(old_pay, new_pay, 1)
        elif new_pay not in t:
            raise SystemExit("dform payload anchor missing")
        old_edpay = ".map((part, i) => ({ label: part.label.trim() || `پارت ${i + 1}`, url: part.url.trim() }))"
        new_edpay = ".map((part, i) => ({ label: part.label.trim() || `پارت ${i + 1}`, size: (part.size ?? '').trim(), url: part.url.trim() }))"
        if old_edpay in t:
            t = t.replace(old_edpay, new_edpay, 1)
        elif new_edpay not in t:
            raise SystemExit("dform edition payload anchor missing")
        old_edrow = ('          <div class="row two">\n'
                     '            <input bind:value={row.parts[partIndex].label} maxlength="60" placeholder={`پارت ${partIndex + 1}`} aria-label={`اسم پارت ${partIndex + 1} نسخه ${index + 1}`} />\n')
        new_edrow = ('          <div class="row part-row">\n'
                     '            <input bind:value={row.parts[partIndex].label} maxlength="60" placeholder={`پارت ${partIndex + 1}`} aria-label={`اسم پارت ${partIndex + 1} نسخه ${index + 1}`} />\n'
                     '            <input bind:value={row.parts[partIndex].size} maxlength="24" dir="ltr" placeholder="2 GB" aria-label={`حجم پارت ${partIndex + 1} نسخه ${index + 1}`} />\n')
        if old_edrow in t:
            t = t.replace(old_edrow, new_edrow, 1)
        elif 'row.parts[partIndex].size' not in t:
            raise SystemExit("dform edition row anchor missing")
        old_row = ('    {#each parts as part, index}\n'
                   '      <div class="row two">\n'
                   '        <input bind:value={parts[index].label} maxlength="60" placeholder={`پارت ${index + 1}`} aria-label={`اسم پارت ${index + 1}`} />\n')
        new_row = ('    {#each parts as part, index}\n'
                   '      <div class="row part-row">\n'
                   '        <input bind:value={parts[index].label} maxlength="60" placeholder={`پارت ${index + 1}`} aria-label={`اسم پارت ${index + 1}`} />\n'
                   '        <input bind:value={parts[index].size} maxlength="24" dir="ltr" placeholder="2 GB" aria-label={`حجم پارت ${index + 1}`} />\n')
        if old_row in t:
            t = t.replace(old_row, new_row, 1)
        elif 'parts[index].size' not in t:
            raise SystemExit("dform row anchor missing")
        if '.row.part-row{' not in t:
            old_css = ".row.two{grid-template-columns: 1fr 1.4fr auto}\n"
            new_css = ".row.two{grid-template-columns: 1fr 1.4fr auto}\n.row.part-row{grid-template-columns: 1fr 0.55fr 1.4fr auto}\n"
            if old_css not in t:
                raise SystemExit("dform css anchor missing")
            t = t.replace(old_css, new_css, 1)
            old_m = "  .row.two{grid-template-columns: 1fr}\n"
            new_m = "  .row.two{grid-template-columns: 1fr}\n  .row.part-row{grid-template-columns: 1fr}\n"
            if old_m in t:
                t = t.replace(old_m, new_m, 1)
        return t

    edit(PARTS_SCHEMA, schema, "schemas/downloads.py (part size)")
    edit(PARTS_SVC, svc, "services/downloads.py (part size)")
    edit(PARTS_GATE, gate, "services/download_gate.py (part size public)")
    edit(PARTS_APITS, apits, "api.ts (part size type)")
    edit(PARTS_LPAGE, lpage, "ListingPage.svelte (part size)")
    edit(PARTS_DFORM, dform, "DownloadForm.svelte (part size)")
    for rel, marker, label in (
        (PARTS_SCHEMA, 'size: str = Field(default="", max_length=24)', "schema part size"),
        (PARTS_SVC, 'part["size"] = size_text', "service part size"),
        (PARTS_GATE, 'out["size"] = size[:24]', "gate part size"),
        (PARTS_APITS, "size?: string; url: string", "api.ts part size"),
        (PARTS_LPAGE, 'class="part-name"', "ListingPage part size"),
        (PARTS_DFORM, ".row.part-row{", "DownloadForm part size"),
    ):
        body = open(os.path.join(root, rel), encoding="utf-8").read()
        if marker not in body:
            print("VERIFY_FAIL: missing marker " + label, file=sys.stderr)
            sys.exit(1)
    return changed


def main():
    parts_changed = apply_parts_size(ROOT)
    print("part size patch: " + (", ".join(parts_changed) if parts_changed else "already up to date"))
    changed = []
    targets = {
        "sw.js": os.path.join(FE, "static", "sw.js"),
        "app.html": os.path.join(FE, "src", "app.html"),
        "SiteHeader.svelte": os.path.join(FE, "src", "lib", "components", "SiteHeader.svelte"),
        "SiteFooter.svelte": os.path.join(FE, "src", "lib", "components", "SiteFooter.svelte"),
        "manifest.webmanifest": os.path.join(FE, "static", "manifest.webmanifest"),
        "api.ts": os.path.join(FE, "src", "lib", "api.ts"),
        "seo.ts": os.path.join(FE, "src", "lib", "seo.ts"),
        "site_content.py": os.path.join(BE, "app", "api", "site_content.py"),
        "app.css": os.path.join(FE, "src", "app.css"),
    }
    for name, path in targets.items():
        if not os.path.isfile(path):
            print("VERIFY_FAIL: missing " + name, file=sys.stderr)
            sys.exit(1)
    if edit(targets["sw.js"], bump_version):
        changed.append("sw.js VERSION")
    for key in ("sw.js", "app.html", "SiteHeader.svelte", "SiteFooter.svelte", "manifest.webmanifest", "api.ts", "seo.ts", "site_content.py"):
        if bump_brand_urls(targets[key]):
            changed.append(key + " ?v=" + V)
    if edit(targets["app.css"], core_fit):
        changed.append("app.css object-fit")

    checks = [
        "RitroHUB.ir/frontend/src/lib/components/SteamHero.svelte",
        "RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte",
        "RitroHUB.ir/frontend/src/lib/components/SiteHeader.svelte",
        "RitroHUB.ir/frontend/src/lib/components/SiteFooter.svelte",
        "RitroHUB.ir/frontend/static/sw.js",
        "RitroHUB.ir/frontend/static/assets/brand/ritrohub-cat.png",
        "RitroHUB.ir/frontend/static/assets/brand/ritrohub-cat.webp",
        "RitroHUB.ir/frontend/static/assets/brand/ritrohub-logo.png",
        "RitroHUB.ir/frontend/static/assets/brand/ritrohub-logo.webp",
        "RitroHUB.ir/frontend/static/assets/brand/website/ritrohub-tile-512.png",
        "RitroHUB.ir/frontend/static/favicon.ico",
        "Ritro_backend/R.i.s.h/app/api/pally_ops.py",
        "Ritro_backend/R.i.s.h/app/services/pally_ops.py",
        "Ritro_backend/R.i.s.h/app/services/par30_json_import.py",
        "Ritro_backend/R.i.s.h/scripts/manage_ops.py",
        "Ritro_backend/R.i.s.h/scripts/import_par30_json.py",
        "Ritro_backend/R.i.s.h/tests/test_r113_par30_clean_pure.py",
    ]
    for rel in checks:
        p = os.path.join(SITE, rel)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            print("VERIFY_FAIL: missing/empty: " + rel, file=sys.stderr)
            sys.exit(1)
    hero = open(os.path.join(SITE, checks[0]), encoding="utf-8").read()
    if 'class="hero"' not in hero and 'class="shero"' not in hero:
        print("VERIFY_FAIL: SteamHero.svelte missing hero layout", file=sys.stderr)
        sys.exit(1)
    sw = open(targets["sw.js"], encoding="utf-8").read()
    if "const VERSION = 'ritro-v8';" not in sw:
        print("VERIFY_FAIL: sw.js VERSION not ritro-v8", file=sys.stderr)
        sys.exit(1)
    for key in ("SiteHeader.svelte", "SiteFooter.svelte", "app.html", "manifest.webmanifest"):
        body = open(targets[key], encoding="utf-8").read()
        if "?v=4" not in body:
            print("VERIFY_FAIL: no ?v=4 brand URL in " + key, file=sys.stderr)
            sys.exit(1)
    print("brand v4 sync ok; changed: " + (", ".join(changed) if changed else "nothing (already up to date)"))
    print("verify ok: %d key files present and non-empty" % len(checks))


if __name__ == "__main__":
    main()
