#!/usr/bin/env python3
"""Apply site batch 1 edits (owner 2026-12-23): remove ads, category pill, genre dedupe, zoom cap, footer credit."""
import os, sys

def rd(p): return open(p, encoding='utf-8').read()
def wr(p, s): open(p, 'w', encoding='utf-8').write(s)

def edit(root):
    FE = os.path.join(root, 'Ritrohub/ritrohub/RitroHUB.ir/frontend')
    BE = os.path.join(root, 'Ritrohub/ritrohub/Ritro_backend/R.i.s.h')

    # ---- backend: site_content.py remove ads ----
    p = os.path.join(BE, 'app/api/site_content.py'); s = rd(p)
    s = s.replace("""from app.services.ad_media import (
    MAX_AD_ANIMATED_BYTES,
    AdImageError,
    convert_ad_image,
)
""", "")
    s = s.replace('    "ads": [],\n', '')
    i = s.index('def _parse_ad_time'); j = s.index('# The channel and the contact address')
    s = s[:i] + s[j:]
    i = s.index('        # Release 75: several ads with a weight')
    j = s.index('        donation = value.get("donation", {})')
    s = s[:i] + '        # Ads removed from the site (owner 2026-12-23); an old draft ads key is dropped.\n        value.pop("ads", None)\n' + s[j:]
    i = s.index('@router.post("/api/admin/site-content/ad-image")'); j = s.index('MAX_BRAND_LOGO_BYTES = 256 * 1024')
    s = s[:i] + s[j:]
    s = s.replace('    return _live_ads(content)\n', '    return content\n')
    i = s.index('    if isinstance(content.get("ads"), list):'); j = s.index('    brand = content.get("brand")')
    s = s[:i] + s[j:]
    s = s.replace("""
    Release 75: an ad picture entered as an https URL is mirrored the same way (and stored
    as WebP by the mirror), so the site never loads an ad image from a foreign origin.
""", "")
    anchor = '    merged.pop("hero", None)\n'
    if 'merged.pop("ads", None)' not in s:
        s = s.replace(anchor, anchor + '    # Ads removed from the site (owner 2026-12-23).\n    merged.pop("ads", None)\n')
    wr(p, s)

    # ---- backend: feed.py canonical genres ----
    p = os.path.join(BE, 'app/services/feed.py'); s = rd(p)
    if 'from app.services.tags import canonical_tag_key, preferred_tag_label' not in s:
        s = s.replace('from app.services.downloads import KIND_LABELS_FA, tag_key\n',
                      'from app.services.downloads import KIND_LABELS_FA, tag_key\nfrom app.services.tags import canonical_tag_key, preferred_tag_label\n')
    if 'row_keys: dict[int, set[str]] = {}' not in s:
        old = """    tag_counts: dict[str, int] = {}
    tag_labels: dict[str, str] = {}
    for row in games_pool:
        for tag in row.tags or []:
            key = tag_key(tag)
            if not key:
                continue
            tag_counts[key] = tag_counts.get(key, 0) + 1
            tag_labels.setdefault(key, str(tag).strip())
    genre_keys = sorted(tag_counts, key=lambda key: (-tag_counts[key], tag_labels[key]))[:8]
    genre_rows: list[tuple[str, list[DownloadListing]]] = []
    for key in genre_keys:
        rows_for_tag = [row for row in games_pool
                        if key in {tag_key(tag) for tag in (row.tags or [])}]
        if rows_for_tag:
            genre_rows.append((tag_labels[key], rows_for_tag[:ROW_LIMIT]))
"""
        new = """    # Canonical genre key + Persian label (Action/اکشن, Adventure/ماجراجویی, Indie/ایندی
    # merge into one bucket so the Browse-by-category row never repeats a genre).
    tag_counts: dict[str, int] = {}
    tag_labels: dict[str, str] = {}
    row_keys: dict[int, set[str]] = {}
    for row in games_pool:
        keys_for_row: set[str] = set()
        for tag in row.tags or []:
            key = canonical_tag_key(tag)
            if not key:
                continue
            keys_for_row.add(key)
            tag_counts[key] = tag_counts.get(key, 0) + 1
            if key not in tag_labels:
                tag_labels[key] = preferred_tag_label(tag)
        row_keys[int(row.id)] = keys_for_row
    genre_keys = sorted(tag_counts, key=lambda key: (-tag_counts[key], tag_labels.get(key, '')))[:8]
    genre_rows: list[tuple[str, list[DownloadListing]]] = []
    for key in genre_keys:
        rows_for_tag = [row for row in games_pool if key in row_keys.get(int(row.id), set())]
        if rows_for_tag:
            genre_rows.append((tag_labels[key], rows_for_tag[:ROW_LIMIT]))
"""
        assert old in s, 'feed old block missing'
        s = s.replace(old, new)
    wr(p, s)

    # ---- backend: roles label ----
    p = os.path.join(BE, 'app/services/roles.py'); s = rd(p)
    s = s.replace('"label": "مدیریت متن‌ها و تبلیغ‌های سایت"', '"label": "مدیریت متن‌های سایت"')
    wr(p, s)

    # ---- +layout.svelte ----
    p = os.path.join(FE, 'src/routes/+layout.svelte'); s = rd(p)
    s = s.replace("  import AdStrip from '$lib/components/AdStrip.svelte';\n", "")
    s = s.replace("  // Admin and auth render their own frame (AdminShell / the sign-in card): no site header, footer or ad strip.\n",
                  "  // Admin and auth render their own frame (AdminShell / the sign-in card): no site header or footer.\n")
    s = s.replace("  // The homepage renders its own Ritro Bar with the same ads, so the global strip is skipped there.\n  let showAdStrip = $derived(page.url.pathname !== '/' && !bare);\n", "")
    s = s.replace("  {#if showAdStrip}<AdStrip ads={content.ads ?? []} donation={content.donation ?? defaultSiteContent.donation ?? null} {locale}/>{/if}\n", "")
    wr(p, s)

    # ---- HomeRow.svelte ----
    p = os.path.join(FE, 'src/lib/components/HomeRow.svelte'); s = rd(p)
    s = s.replace("  import AdTile from '$lib/components/AdTile.svelte';\n", "")
    s = s.replace("  import { pickInlineAds, randomPositions, type AdSlot } from '$lib/ads';\n", "")
    s = s.replace("""    empty = '',
    ads = [] as AdSlot[]
  } = $props();""", """    empty = ''
  } = $props();""")
    i = s.find('  let inlineAd = $state')
    if i != -1:
        j = s.index('</script>', i)
        s = s[:i] + s[j:]
    s = s.replace("""        {#if inlineAd && inlineAd.index === index}
          <AdTile ad={inlineAd.ad} variant="portrait" {locale} />
        {/if}
""", "")
    wr(p, s)

    # ---- SteamList.svelte (full rewrite) ----
    p = os.path.join(FE, 'src/lib/components/SteamList.svelte')
    wr(p, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_steamlist_new.svelte'), encoding='utf-8').read())

    # ---- DirectoryView.svelte ----
    p = os.path.join(FE, 'src/lib/components/DirectoryView.svelte'); s = rd(p)
    s = s.replace("  import type { AdSlot } from '$lib/ads';\n", "")
    s = s.replace("    ads = [] as AdSlot[],\n", "")
    s = s.replace("    <SteamList {items} {locale} {signedIn} {ads} {saved} {onToggle} {downloadHref} {onDownload} />",
                  "    <SteamList {items} {locale} {signedIn} {saved} {onToggle} {downloadHref} {onDownload} />")
    wr(p, s)

    # ---- downloads/+page.svelte ----
    p = os.path.join(FE, 'src/routes/downloads/+page.svelte'); s = rd(p)
    s = s.replace("  ads={((data as any).siteContent?.ads ?? [])}\n", "")
    wr(p, s)

    # ---- api.ts ----
    p = os.path.join(FE, 'src/lib/api.ts'); s = rd(p)
    s = s.replace("  ads?: { image_url: string; url: string; title?: string; text?: string; order?: number; active: boolean; published?: boolean }[];\n", "")
    s = s.replace("  ads: [],\n", "")
    wr(p, s)

    # ---- admin nav.ts ----
    p = os.path.join(FE, 'src/lib/admin/nav.ts'); s = rd(p)
    s = s.replace("{ key: 'identity', label: 'سایت و تبلیغات', href: '/admin/identity', cap: 'ads', hint: 'متن‌های سایت، جایگاه‌های تبلیغ، گالری تصاویر و پیش‌نویس‌ها' }",
                  "{ key: 'identity', label: 'سایت', href: '/admin/identity', cap: 'ads', hint: 'متن‌های سایت، گالری تصاویر و پیش‌نویس‌ها' }")
    wr(p, s)

    # ---- admin owner page ----
    p = os.path.join(FE, 'src/routes/admin/owner/+page.svelte'); s = rd(p)
    s = s.replace("title: 'متن‌ها و تبلیغ‌های سایت', text: 'تغییر متن‌های سایت و جایگاه‌های تبلیغ؛ ذخیره با پیش‌نویس جداست و با انتشار زنده می‌شه'",
                  "title: 'متن‌های سایت', text: 'تغییر متن‌های سایت؛ ذخیره با پیش‌نویس جداست و با انتشار زنده می‌شه'")
    wr(p, s)

    # ---- admin identity page ----
    p = os.path.join(FE, 'src/routes/admin/identity/+page.svelte'); s = rd(p)
    s = s.replace("  import AdStrip from '$lib/components/AdStrip.svelte';\n", "")
    s = s.replace("""   * /admin/identity — the site-content panel: brand words, the home headline, the three ad
   * slots, the donation link, the navigation JSON and the footer lines. Every save is a""",
"""   * /admin/identity — the site-content panel: brand words, the home headline, the donation
   * link, the navigation JSON and the footer lines. Every save is a""")
    s = s.replace("""      appearance: normalizeAppearance(base.appearance),
      ads: normalizeAds(base.ads)
    } as SiteContent;""", """      appearance: normalizeAppearance(base.appearance)
    } as SiteContent;""")
    i = s.index('  type AdSlot = {'); j = s.index('  function updateDonation(')
    s = s[:i] + s[j:]
    i = s.index('  async function uploadAdImage('); j = s.index('  let mediaTab = ')
    s = s[:i] + s[j:]
    s = s.replace('title="سایت و تبلیغات"', 'title="سایت"')
    s = s.replace('href="/admin/identity">سایت و تبلیغات</a>', 'href="/admin/identity">سایت</a>')
    i = s.index('  <div class="simple-card">\n    <h2>نوار تبلیغاتی</h2>')
    j = s.index('  <div class="simple-card">\n    <h2>کانال، ارتباط و حذف محتوا</h2>')
    donation_card = '''  <div class="simple-card">
    <h2>لینک حمایت</h2>
    <div class="field">
      <label for="donation-url">لینک حمایت (HTTPS)</label>
      <input id="donation-url" dir="ltr" type="url" value={content.donation?.url ?? ''} oninput={(event) => updateDonation('url', event.currentTarget.value)} placeholder="https://donito.me/ritro" />
    </div>
    <div class="check">
      <Switch checked={content.donation?.enabled ?? false} label="لینک حمایت از Ritrohub نشون داده بشه"
              onchange={(value) => updateDonation('enabled', value)} />
    </div>
  </div>

'''
    s = s[:i] + donation_card + s[j:]
    wr(p, s)

    # ---- footer: Powered by Technologist next to Ritro name ----
    p = os.path.join(FE, 'src/lib/components/SiteFooter.svelte'); s = rd(p)
    old_brand = '''    <div class="ft-brandrow">
      <a class="footer-brand" href="/" aria-label="ریتروهاب">
        <picture>
          <source srcset="/assets/brand/ritrohub-cat.webp?v=4" type="image/webp" />
          <img class="footer-cat" src="/assets/brand/ritrohub-cat.png?v=4" alt="" width="512" height="512" loading="lazy" decoding="async" />
        </picture>
        <picture>
          <source srcset="/assets/brand/ritrohub-logo.webp?v=4" type="image/webp" />
          <img class="footer-logotype" src="/assets/brand/ritrohub-logo.png?v=4" alt="ریتروهاب" width="519" height="161" loading="lazy" decoding="async" />
        </picture>
      </a>
      {#if content.donation?.enabled && content.donation.url}
        <a class="footer-support" href={content.donation.url} target="_blank" rel="noopener noreferrer">♡ {locale === 'en' ? 'Support Ritro' : 'حمایت از ریترو'}</a>
      {/if}
    </div>'''
    new_brand = '''    <div class="ft-brandrow">
      <div class="ft-brandpair">
        <a class="footer-brand" href="/" aria-label="ریتروهاب">
          <picture>
            <source srcset="/assets/brand/ritrohub-cat.webp?v=4" type="image/webp" />
            <img class="footer-cat" src="/assets/brand/ritrohub-cat.png?v=4" alt="" width="512" height="512" loading="lazy" decoding="async" />
          </picture>
          <picture>
            <source srcset="/assets/brand/ritrohub-logo.webp?v=4" type="image/webp" />
            <img class="footer-logotype" src="/assets/brand/ritrohub-logo.png?v=4" alt="ریتروهاب" width="519" height="161" loading="lazy" decoding="async" />
          </picture>
        </a>
        <a class="powered-by" href="https://tcnl.ir/" target="_blank" rel="noopener">
          <img src="/assets/brand/powered-by-technologist.png" alt="" width="22" height="26" loading="lazy" decoding="async" />
          <span>{locale === 'en' ? 'Powered by Technologist' : 'قدرت‌گرفته از تکنولوژیست'}</span>
        </a>
      </div>
      {#if content.donation?.enabled && content.donation.url}
        <a class="footer-support" href={content.donation.url} target="_blank" rel="noopener noreferrer">♡ {locale === 'en' ? 'Support Ritro' : 'حمایت از ریترو'}</a>
      {/if}
    </div>'''
    if old_brand in s:
        s = s.replace(old_brand, new_brand)
        old_bottom = '''    <div class="footer-bottom">
      <div class="ft-powered">
        <a class="powered-by" href="https://tcnl.ir/" target="_blank" rel="noopener">
          <img src="/assets/brand/powered-by-technologist.png" alt="" width="22" height="26" loading="lazy" decoding="async" />
          <span>قدرت گرفته از تکنولوژیست</span>
        </a>
      </div>
    </div>
'''
        s = s.replace(old_bottom, '')
    wr(p, s)

    # ---- footer css ----
    p = os.path.join(FE, 'src/app.css'); s = rd(p)
    old = '.footer-support{display:inline-flex;align-items:center;gap:var(--s2);background:var(--surface-2);padding:8px 12px;font-size:var(--fs-cap);color:var(--w-72)}'
    if '.ft-brandpair' not in s:
        s = s.replace(old, '.ft-brandpair{display:inline-flex;align-items:center;gap:var(--s3);flex-wrap:wrap;min-width:0}\n.powered-by{display:inline-flex;align-items:center;gap:6px;color:var(--w-56);font-size:var(--fs-cap);white-space:nowrap}\n.powered-by img{height:22px;width:auto;object-fit:contain}\n.powered-by:hover{color:var(--ink)}\n' + old)
    wr(p, s)

    # ---- category pill ----
    p = os.path.join(FE, 'src/glass-dusk-6.css'); s = rd(p)
    old = '''.site-shell .scat-pill {
  position: absolute;
  z-index: 2;
  top: 50%;
  inset-inline: 8px;
  transform: translateY(-50%);
  display: grid;
  place-items: center;
  padding: 8px 6px;
  background: rgba(0, 0, 0, .86);
  border: 1px solid var(--gd-line-2);
  color: #fff;
  font-family: var(--face-title);
  font-weight: 800;
  font-size: 17px;
  line-height: 1.25;
  text-align: center;
  overflow-wrap: anywhere;
}'''
    new = '''.site-shell .scat-pill {
  position: absolute;
  z-index: 2;
  top: 50%;
  inset-inline: 8px;
  transform: translateY(-50%);
  display: grid;
  place-items: center;
  padding: 8px 6px;
  background: transparent;
  border: 0;
  color: #fff;
  font-family: var(--face-title);
  font-weight: 800;
  font-size: 17px;
  line-height: 1.25;
  text-align: center;
  overflow-wrap: anywhere;
  text-shadow: 0 1px 2px rgba(0, 0, 0, .9), 0 0 10px rgba(0, 0, 0, .65);
}'''
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

    # ---- homepage categories dedupe ----
    p = os.path.join(FE, 'src/routes/+page.svelte'); s = rd(p)
    old = '''    for (const g of genreChips) {
      const key = String(g.tag).toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      const matched = (heroPool as any[]).filter((c: any) =>
        asList(c?.tags).some((t: any) => String(t).toLowerCase() === key)
      );
      const covers = coverList(matched);
      out.push({
        label: g.tag,
        count: Number(g.count || 0),
        image: covers[0] ?? '',
        covers,
        href: `/downloads?tag=${encodeURIComponent(g.value ?? g.tag)}`
      });
    }'''
    new = '''    for (const g of genreChips) {
      // Canonical genre key + Persian label: Action/اکشن and Indie/ایندی never show twice.
      const info = genreInfo(g.tag) ?? genreInfo(g.value);
      if (!info) continue;
      const existing = indexByKey.get(info.key);
      const matched = (heroPool as any[]).filter((c: any) =>
        asList(c?.tags).some((t: any) => (genreInfo(t)?.key ?? String(t).toLowerCase()) === info.key)
      );
      const covers = coverList(matched);
      if (existing !== undefined) {
        out[existing].count = Math.max(out[existing].count, Number(g.count || 0));
        if (!out[existing].covers.length && covers.length) {
          out[existing].covers = covers;
          out[existing].image = covers[0] ?? '';
        }
        continue;
      }
      indexByKey.set(info.key, out.length);
      out.push({
        label: info.label,
        count: Number(g.count || 0),
        image: covers[0] ?? '',
        covers,
        href: `/downloads?tag=${encodeURIComponent(g.value ?? info.label)}`
      });
    }'''
    if old in s:
        s = s.replace(old, new)
    old2 = '''    const out: { label: string; count: number; image: string; covers: string[]; href: string }[] = [];
    const seen = new Set<string>();
    for (const row of rawGenreRows) {'''
    new2 = '''    const out: { label: string; count: number; image: string; covers: string[]; href: string }[] = [];
    const seen = new Set<string>();
    const indexByKey = new Map<string, number>();
    for (const row of rawGenreRows) {'''
    if old2 in s:
        s = s.replace(old2, new2)
    old3 = '''      if (!label || seen.has(key)) continue;
      seen.add(key);
      const covers = coverList(items, row?.covers);'''
    new3 = '''      if (!label || seen.has(key)) continue;
      seen.add(key);
      indexByKey.set(key, out.length);
      const covers = coverList(items, row?.covers);'''
    if old3 in s:
        s = s.replace(old3, new3)
    wr(p, s)

    # ---- zoom cap in app.html ----
    p = os.path.join(FE, 'src/app.html'); s = rd(p)
    script = '''    <script>
      // Desktop/laptop: page zoom is capped at 150% (owner 2026-12-23).
      (function () {
        if (!window.matchMedia || !window.matchMedia('(hover:hover) and (pointer:fine)').matches) return;
        var CAP = 1.5, baseline = 1;
        function dpr() { return window.devicePixelRatio || 1; }
        try {
          var key = 'ritro.zoomBase';
          var saved = JSON.parse(localStorage.getItem(key) || 'null');
          if (saved && saved.sw === screen.width && saved.sh === screen.height && saved.d > 0) baseline = saved.d;
          else {
            baseline = dpr();
            localStorage.setItem(key, JSON.stringify({ sw: screen.width, sh: screen.height, d: baseline }));
          }
        } catch (e) { baseline = dpr(); }
        function atCap() { return baseline > 0 && dpr() / baseline >= CAP - 0.01; }
        function block(event) {
          if (!atCap()) return;
          if (event.cancelable) event.preventDefault();
          event.stopImmediatePropagation();
        }
        window.addEventListener('wheel', function (event) {
          if (event.ctrlKey && event.deltaY < 0) block(event);
        }, { capture: true, passive: false });
        window.addEventListener('keydown', function (event) {
          if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
          var k = event.key;
          if (k === '+' || k === '=' || k === 'Add' || event.code === 'Equal' || event.code === 'NumpadAdd') block(event);
        }, { capture: true, passive: false });
        document.addEventListener('gesturestart', function (event) {
          if (baseline > 0 && (dpr() / baseline) * Number(event.scale || 1) >= CAP) block(event);
        }, { capture: true, passive: false });
      })();
    </script>
'''
    anchor = '    <!-- The two faces the first paint needs: body text and Persian display headings. -->'
    if 'ritro.zoomBase' not in s:
        s = s.replace(anchor, script + anchor)
    wr(p, s)

    # ---- delete ad files ----
    for rel in [
        'Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/ads.ts',
        'Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/AdStrip.svelte',
        'Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/AdTile.svelte',
        'Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/services/ad_media.py',
    ]:
        fp = os.path.join(root, rel)
        if os.path.exists(fp):
            os.remove(fp)


def push(root, message):
    import subprocess, time
    env = dict(os.environ)
    subprocess.run(["git", "config", "user.name", "pally-sync"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "pally-sync@users.noreply.github.com"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root).returncode == 0:
        print("nothing to commit")
        return
    subprocess.run(["git", "commit", "-m", message], cwd=root, check=True)
    for _ in range(5):
        if subprocess.run(["git", "pull", "--rebase", "origin", "main"], cwd=root).returncode == 0 \
                and subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=root).returncode == 0:
            print("pushed")
            return
        time.sleep(3)
    raise SystemExit("push failed")

if __name__ == '__main__':
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    edit(root)
    print('patch1 applied')
    push(root, "site: remove ads, category tile text, genre dedupe, PC zoom cap 150%, footer credit")
