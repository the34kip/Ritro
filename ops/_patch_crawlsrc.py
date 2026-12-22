#!/usr/bin/env python3
"""Site batch 3: tolerant search + live search suggestions, merged account/profile page, SW v5
(Opera black page recovery), and restore the missing BACKGROUND_PRESETS used by site content."""
import os

def rd(p): return open(p, encoding='utf-8').read()
def wr(p, s): open(p, 'w', encoding='utf-8').write(s)

SEARCH_TEXT = '''"""Tolerant search tokens for listing search (owner 2026-12-23, pure stdlib)."""
from __future__ import annotations

import re

FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
LATIN = "0123456789"


def _latin_digits(text: str) -> str:
    out = []
    for ch in text:
        if ch in FA_DIGITS:
            out.append(LATIN[FA_DIGITS.index(ch)])
        elif ch in AR_DIGITS:
            out.append(LATIN[AR_DIGITS.index(ch)])
        else:
            out.append(ch)
    return "".join(out)


def _persian_digits(text: str) -> str:
    return "".join(FA_DIGITS[int(ch)] if ch.isdigit() and ch.isascii() else ch for ch in text)


def fold_text(raw) -> str:
    text = str(raw or "")
    text = text.replace("\\u064a", "\\u06cc").replace("\\u0643", "\\u06a9")
    text = text.replace("\\u200c", " ").replace("-", " ").replace("_", " ")
    text = text.replace("ك", "ک").replace("ي", "ی").replace("ى", "ی")
    text = text.lower()
    return " ".join(text.split())


def search_tokens(raw, limit: int = 6) -> list[list[str]]:
    folded = fold_text(raw)[:80]
    words = [word for word in re.split(r"\\s+", folded) if word][:limit]
    groups: list[list[str]] = []
    for word in words:
        variants: list[str] = []

        def add(value: str) -> None:
            value = value.strip()
            if value and value not in variants:
                variants.append(value)

        add(word)
        add(_latin_digits(word))
        add(_persian_digits(word))
        groups.append(variants)
    return groups
'''

def edit(root):
    FE = os.path.join(root, 'Ritrohub/ritrohub/RitroHUB.ir/frontend')
    BE = os.path.join(root, 'Ritrohub/ritrohub/Ritro_backend/R.i.s.h')

    # ---- new search_text service ----
    p = os.path.join(BE, 'app/services/search_text.py')
    if not os.path.exists(p):
        wr(p, SEARCH_TEXT)

    # ---- backend tolerant search ----
    p = os.path.join(BE, 'app/api/downloads.py'); s = rd(p)
    old = """    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC_STATUS)
    if q.strip():
        needle = f"%{q.strip()[:80]}%"
        query = query.filter(or_(
            DownloadListing.title.ilike(needle),
            DownloadListing.summary.ilike(needle),
            DownloadListing.body.ilike(needle),
            DownloadListing.source_site_name.ilike(needle),
            DownloadListing.contributor_name.ilike(needle),
            cast(DownloadListing.tags, Text).ilike(needle),
            cast(DownloadListing.tags_pending, Text).ilike(needle),
        ))"""
    new = """    query = db.query(DownloadListing).filter(DownloadListing.status == PUBLIC_STATUS)
    if q.strip():
        # Tolerant search (owner 2026-12-23): Arabic/Persian letter variants and half-spaces
        # fold together, every word must match, and a word without spaces matches a spaced
        # title too. Digits match in both Persian and Latin.
        from app.services.search_text import search_tokens
        tokens = search_tokens(q)
        compact_title = func.replace(func.replace(func.replace(DownloadListing.title, ' ', ''), '\\u200c', ''), '-', '')
        if tokens:
            for variants in tokens:
                clauses = []
                for token in variants:
                    like = f"%{token}%"
                    compact_token = token.replace(' ', '')
                    clauses.extend([
                        DownloadListing.title.ilike(like),
                        DownloadListing.slug.ilike(f"%{compact_token}%"),
                        DownloadListing.summary.ilike(like),
                        DownloadListing.body.ilike(like),
                        DownloadListing.source_site_name.ilike(like),
                        DownloadListing.contributor_name.ilike(like),
                        cast(DownloadListing.tags, Text).ilike(like),
                        cast(DownloadListing.tags_pending, Text).ilike(like),
                        compact_title.ilike(f"%{compact_token}%"),
                    ])
                query = query.filter(or_(*clauses))"""
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

    # ---- site_content BACKGROUND_PRESETS ----
    p = os.path.join(BE, 'app/api/site_content.py'); s = rd(p)
    if 'BACKGROUND_PRESETS =' not in s:
        anchor = "HEX_COLOR = re.compile(r\"^#[0-9a-fA-F]{6}$\")\n"
        s = s.replace(anchor, anchor + '\n# Background presets the admin page offers (same list as frontend BG_PRESETS).\nBACKGROUND_PRESETS = {"plain", "checker", "dots", "scanlines", "grid", "glow", "image", "noise"}\n')
    wr(p, s)

    # ---- account page: all sections on one page ----
    p = os.path.join(FE, 'src/routes/account/+page.svelte'); s = rd(p)
    old = """    <div class="tabs" role="tablist" aria-label="بخش‌های حساب">
      <button class="tab" class:active={tab === 'library'} role="tab" aria-selected={tab === 'library'} type="button" onclick={() => (tab = 'library')}>کتابخانه</button>
      <button class="tab" class:active={tab === 'profile'} role="tab" aria-selected={tab === 'profile'} type="button" onclick={() => (tab = 'profile')}>پروفایل</button>
      <button class="tab" class:active={tab === 'security'} role="tab" aria-selected={tab === 'security'} type="button" onclick={() => (tab = 'security')}>امنیت</button>
    </div>

    {#if tab === 'library'}
      <div class="account-panel">
        <div class="section-head">
          <div class="titles"><h2>کتابخانهٔ من</h2></div>
          <a class="more" href="/account/library">صفحهٔ کتابخانه</a>
        </div>"""
    new = """    <nav class="tabs account-jump" aria-label="بخش‌های حساب">
      <a class="tab" href="#library">کتابخانه</a>
      <a class="tab" href="#profile">پروفایل و اچیومنت‌ها</a>
      <a class="tab" href="#security">امنیت</a>
    </nav>

    <div class="account-panel" id="library">
        <div class="section-head">
          <div class="titles"><h2>کتابخانهٔ من</h2></div>
        </div>"""
    if old in s:
        s = s.replace(old, new)
    old = """      </div>
    {:else if tab === 'profile'}
      <div class="account-panel">"""
    new = """      </div>
      <div class="account-panel" id="profile">"""
    if old in s:
        s = s.replace(old, new)
    old = """      </div>
    {:else}
      <div class="account-panel">
        <div class="devices simple-card">"""
    new = """      </div>
      <div class="account-panel" id="security">
        <div class="devices simple-card">"""
    if old in s:
        s = s.replace(old, new)
    old = """        </div>
      </div>
    {/if}
    {#if error}<div class="error">{error}</div>"""
    new = """        </div>
      </div>
    {#if error}<div class="error">{error}</div>"""
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

    p = os.path.join(FE, 'src/routes/account/library/+page.ts')
    wr(p, """import { redirect } from '@sveltejs/kit';
import type { PageLoad } from './$types';

// Owner 2026-12-23: profile and account are one page now; the old library address lands there.
export const load: PageLoad = async () => {
  redirect(308, '/account#library');
};
""")
    p = os.path.join(FE, 'src/routes/account/favourites/+server.ts'); s = rd(p)
    s = s.replace("redirect(308, `/account/library${url.search}`);", "redirect(308, `/account#library`);")
    wr(p, s)

    # ---- SiteHeader live suggestions ----
    p = os.path.join(FE, 'src/lib/components/SiteHeader.svelte'); s = rd(p)
    old = """  let qValue = $state('');
  let searchFocused = $state(false);
  let recentSearches = $state<string[]>([]);
  let searchWrap: HTMLDivElement | undefined = $state();
"""
    new = """  let qValue = $state('');
  let searchFocused = $state(false);
  let recentSearches = $state<string[]>([]);
  let searchWrap: HTMLDivElement | undefined = $state();

  // Live search (owner 2026-12-23): typing two or more letters asks the directory for the
  // best matching games, mods and فارسی‌سازها and lists them right under the field.
  type Suggestion = { slug: string; title: string; kind: string; cover: string };
  let suggestions = $state<Suggestion[]>([]);
  let suggestTotal = $state(0);
  let suggestBusy = $state(false);
  let suggestSeq = 0;
  const KIND_FA: Record<string, string> = { game: 'بازی', mod: 'مود', localization: 'فارسی‌ساز', tool: 'ابزار', featured: 'ویژه' };
  function kindLabel(kind: string): string {
    if (locale === 'en') return ({ game: 'Game', mod: 'Mod', localization: 'Localization', tool: 'Tool', featured: 'Featured' } as Record<string, string>)[kind] ?? kind;
    return KIND_FA[kind] ?? kind;
  }
  $effect(() => {
    const term = normalizeQuery(qValue);
    if (typeof window === 'undefined' || !searchFocused || term.length < 2) {
      suggestions = []; suggestTotal = 0; suggestBusy = false;
      return;
    }
    const seq = ++suggestSeq;
    suggestBusy = true;
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/downloads?q=${encodeURIComponent(term)}&limit=6&sort=popular`);
        if (!res.ok) throw new Error('search');
        const payload = await res.json();
        if (seq !== suggestSeq) return;
        suggestions = (payload.items ?? []).map((it: any) => ({
          slug: String(it.slug ?? ''),
          title: String(it.title ?? ''),
          kind: String(it.kind ?? ''),
          cover: String(it.cover ?? (Array.isArray(it.images) ? it.images[0] : '') ?? '')
        })).filter((it: Suggestion) => it.slug);
        suggestTotal = Number(payload.total ?? suggestions.length);
      } catch {
        if (seq === suggestSeq) { suggestions = []; suggestTotal = 0; }
      } finally {
        if (seq === suggestSeq) suggestBusy = false;
      }
    }, 180);
    return () => clearTimeout(timer);
  });
"""
    if old in s:
        s = s.replace(old, new)
    old = "      {#if searchFocused && !qValue.trim() && recentSearches.length}"
    new = """      {#if searchFocused && qValue.trim().length >= 2}
        <div class="recent-search-panel live-search-panel" role="listbox" aria-label={locale === 'en' ? 'Search suggestions' : 'پیشنهاد جست‌وجو'}>
          {#if suggestions.length}
            {#each suggestions as item (item.slug)}
              <a class="live-search-item" href={`/downloads/${item.slug}`} role="option" aria-selected="false" onclick={() => (searchFocused = false)}>
                {#if item.cover}
                  <img class="live-search-cover" src={item.cover} alt="" width="28" height="42" loading="lazy" decoding="async" />
                {:else}
                  <span class="live-search-cover live-search-blank" aria-hidden="true">{(item.title || 'R').slice(0, 1)}</span>
                {/if}
                <span class="live-search-title"><bdi dir="auto">{item.title}</bdi></span>
                <span class="live-search-kind">{kindLabel(item.kind)}</span>
              </a>
            {/each}
            <a class="live-search-all" href={`/downloads?q=${encodeURIComponent(normalizeQuery(qValue))}`} onclick={() => (searchFocused = false)}>
              {locale === 'en' ? `All ${suggestTotal} results` : `همهٔ ${suggestTotal.toLocaleString('fa-IR')} نتیجه`}
            </a>
          {:else if !suggestBusy}
            <div class="live-search-empty">{locale === 'en' ? 'Nothing matched — try another word' : 'چیزی پیدا نشد، یه عبارت دیگه امتحان کن'}</div>
          {:else}
            <div class="live-search-empty">{locale === 'en' ? 'Searching…' : 'داره می‌گرده…'}</div>
          {/if}
        </div>
      {:else if searchFocused && !qValue.trim() && recentSearches.length}"""
    if old in s:
        s = s.replace(old, new)
    old = "  .recent-search-item:hover,.recent-search-item:focus-visible{background:var(--surface-3);color:var(--accent)}"
    new = """  .recent-search-item:hover,.recent-search-item:focus-visible{background:var(--surface-3);color:var(--accent)}
  .live-search-panel{gap:0;padding:4px 0;max-width:420px}
  .live-search-item{display:flex;align-items:center;gap:8px;padding:6px 10px;color:var(--ink);text-decoration:none;min-width:0}
  .live-search-item:hover,.live-search-item:focus-visible{background:var(--surface-3);color:var(--accent)}
  .live-search-cover{flex:none;width:28px;height:42px;object-fit:cover;background:var(--surface-3)}
  .live-search-blank{display:grid;place-items:center;font-family:var(--face-display);font-weight:800;color:var(--accent)}
  .live-search-title{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:var(--fs-meta)}
  .live-search-kind{flex:none;font-size:var(--fs-cap);color:var(--w-56)}
  .live-search-all{display:flex;align-items:center;justify-content:center;padding:8px 10px;font-size:var(--fs-cap);color:var(--accent);text-decoration:none}
  .live-search-all:hover{background:var(--surface-3)}
  .live-search-empty{padding:10px;font-size:var(--fs-cap);color:var(--w-56)}"""
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

    # ---- SW v5 ----
    p = os.path.join(FE, 'static/sw.js'); s = rd(p)
    s = s.replace("const VERSION = 'ritro-v4';", "const VERSION = 'ritro-v5';")
    old = """    const response = await fetch(request);
    if (response && response.ok && response.type === 'basic') {
      cache.put(request, response.clone()).then(() => trimPageCache(cache)).catch(() => {});
    }
    return response;"""
    new = """    const response = await fetch(request, { cache: 'no-store' });
    // Only a clean 200 page is kept: maintenance (503) and errors never become the cached page.
    if (response && response.ok && response.status === 200 && response.type === 'basic') {
      cache.put(request, response.clone()).then(() => trimPageCache(cache)).catch(() => {});
    }
    return response;"""
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

    # ---- pwa update ----
    p = os.path.join(FE, 'src/lib/pwa.ts'); s = rd(p)
    old = """  started = true;
  navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
    /* Offline use is a bonus: a refused registration must never break the page. */
  });
}"""
    new = """  started = true;
  navigator.serviceWorker
    .register('/sw.js', { scope: '/', updateViaCache: 'none' })
    .then((registration) => {
      // Pick up a new worker straight away and check for updates on every load.
      registration.update().catch(() => {});
    })
    .catch(() => {
      /* Offline use is a bonus: a refused registration must never break the page. */
    });
  // After a deploy a fresh worker takes over: reload once so an old cached bundle can
  // never leave the page dark (owner 2026-12-23: black page in Opera).
  if (!window.sessionStorage.getItem('ritro_sw_reloaded')) {
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      try {
        window.sessionStorage.setItem('ritro_sw_reloaded', '1');
        window.location.reload();
      } catch { /* storage blocked: keep the page as it is */ }
    });
  }
}"""
    if old in s:
        s = s.replace(old, new)
    wr(p, s)

    # ---- app.html fallback colours ----
    p = os.path.join(FE, 'src/app.html'); s = rd(p)
    old = '    <meta name="theme-color" content="#000000" />'
    if 'background:#0a0a0a' not in s:
        s = s.replace(old, old + '\n    <style>html,body{margin:0;background:#0a0a0a;color:#eaeaea}</style>')
    wr(p, s)

    # ---- apply_sync expects sw v5 ----
    p = os.path.join(root, 'scripts/apply_sync.py'); s = rd(p)
    s = s.replace("VERSION 'ritro-v4'", "VERSION 'ritro-v5'")
    s = s.replace("const VERSION = 'ritro-v4';", "const VERSION = 'ritro-v5';")
    wr(p, s)

def push(root, message):
    import subprocess, time
    subprocess.run(["git", "config", "user.name", "pally-sync"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "pally-sync@users.noreply.github.com"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root).returncode == 0:
        print("nothing to commit"); return
    subprocess.run(["git", "commit", "-m", message], cwd=root, check=True)
    for _ in range(5):
        if subprocess.run(["git", "pull", "--rebase", "origin", "main"], cwd=root).returncode == 0 \
                and subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=root).returncode == 0:
            print("pushed"); return
        time.sleep(3)
    raise SystemExit("push failed")

if __name__ == '__main__':
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    edit(root)
    print('patch3 applied')
    push(root, "site: tolerant live search, one account+profile page, SW v5 recovery, site-content presets fix")
