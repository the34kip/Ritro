<script lang="ts">
  /**
   * Release 104: the header is brand, one search field and the account — nothing else.
   * Navigation lives in the dock, so the bar stays 56px and quiet on every width.
   * On a phone the search field is hidden (the dock carries the search tile); brand and
   * account remain.
   * Release 116: the search field remembers the last few searches in this browser and
   * offers them under the box while it is focused and empty, and it tidies the query
   * (Arabic yeh/kaf, half-space) before it is sent to /downloads.
   */
  import { page } from '$app/state';
  import type { SiteContent } from '$lib/api';
  import { onMount } from 'svelte';
  import { getRecentSearches, rememberSearch, clearRecentSearches, normalizeQuery } from '$lib/recent';

  type Viewer = { username?: string; display_name?: string; avatar_url?: string; role?: string } | null;

  let {
    content: _content,
    currentUser = null,
    locale = 'fa'
  }: { content: SiteContent; currentUser?: Viewer; locale?: 'fa' | 'en' } = $props();

  let avatarFailed = $state(false);
  // Release 107: once the page has scrolled a little, the header firms its background and
  // slides in the accent hairline (see app.css). Passive listener, nothing else moves.
  let scrolled = $state(false);
  $effect(() => {
    if (typeof window === 'undefined') return;
    const onScroll = () => (scrolled = window.scrollY > 6);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  });
  let displayName = $derived(currentUser ? String(currentUser.display_name || currentUser.username || '') : '');
  let initial = $derived((displayName || 'R').trim().slice(0, 1).toUpperCase());
  let isAccount = $derived(page.url.pathname.startsWith('/account'));
  let showSearch = $derived(!page.url.pathname.startsWith('/downloads'));

  // Release 116: recent searches in this browser.
  let qValue = $state('');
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

  function loadRecent() {
    recentSearches = getRecentSearches();
  }
  onMount(loadRecent);

  function submitSearch() {
    const clean = normalizeQuery(qValue);
    qValue = clean;
    if (clean.length >= 2) {
      rememberSearch(clean);
      loadRecent();
    }
    searchFocused = false;
  }
  function clearSearches() {
    clearRecentSearches();
    recentSearches = [];
  }
  function onWindowClick(event: MouseEvent) {
    if (!searchFocused || !searchWrap) return;
    const target = event.target as Node | null;
    if (target && !searchWrap.contains(target)) searchFocused = false;
  }
</script>

<svelte:window onclick={onWindowClick} />

<header class="site-header" class:is-scrolled={scrolled}>
  <div class="header-inner">
    <a class="brand" href="/" aria-label="ریتروهاب — خانه">
      <picture>
        <source srcset="/assets/brand/ritrohub-cat.webp?v=4" type="image/webp" />
        <img class="brand-mark" src="/assets/brand/ritrohub-cat.png?v=4" alt="" width="32" height="32" decoding="async" />
      </picture>
      <picture>
        <source srcset="/assets/brand/ritrohub-logo.webp?v=4" type="image/webp" />
        <img class="brand-wordmark" src="/assets/brand/ritrohub-logo.png?v=4" alt="ریتروهاب" width="519" height="161" decoding="async" />
      </picture>
    </a>

    {#if showSearch}
    <div class="header-search-wrap" bind:this={searchWrap}>
      <form class="header-search" method="GET" action="/downloads" role="search" onsubmit={submitSearch}>
        <span class="search-glyph"><img decoding="async" class="px-icon" src="/assets/icons/pixel/search.png" width="16" height="16" alt="" aria-hidden="true" style="image-rendering:pixelated" /></span>
        <input type="search" name="q" maxlength="80" bind:value={qValue} onfocus={() => (searchFocused = true)} placeholder={locale === 'en' ? 'Search a game, mod or localization' : 'دنبال بازی، مود یا فارسی‌ساز بگرد'} aria-label={locale === 'en' ? 'Search Ritro' : 'جست‌وجو در ریتروهاب'} autocomplete="off" />
      </form>
      {#if searchFocused && qValue.trim().length >= 2}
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
      {:else if searchFocused && !qValue.trim() && recentSearches.length}
        <div class="recent-search-panel" role="listbox" aria-label={locale === 'en' ? 'Recent searches' : 'جستجوهای اخیر'}>
          <div class="recent-search-head">
            <span class="eyebrow">{locale === 'en' ? 'Recent searches' : 'جستجوهای اخیر'}</span>
            <button class="recent-search-clear" type="button" onclick={clearSearches}>{locale === 'en' ? 'Clear' : 'پاک کردن'}</button>
          </div>
          {#each recentSearches as term (term)}
            <a class="recent-search-item" href={`/downloads?q=${encodeURIComponent(term)}`} role="option" aria-selected="false" onclick={() => (searchFocused = false)}>
              <img decoding="async" class="px-icon" src="/assets/icons/pixel/search.png" width="12" height="12" alt="" aria-hidden="true" style="image-rendering:pixelated" />
              <bdi dir="auto">{term}</bdi>
            </a>
          {/each}
        </div>
      {/if}
    </div>
    {/if}

    {#if currentUser}
      <a class="header-account" href="/account" aria-current={isAccount ? 'page' : undefined} title={displayName || (locale === 'en' ? 'Account' : 'حساب')}>
        {#if currentUser.avatar_url && !avatarFailed}
          <img class="account-avatar" src={currentUser.avatar_url} alt="" width="24" height="24" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror={() => (avatarFailed = true)} />
        {:else}
          <span class="account-avatar" aria-hidden="true">{initial}</span>
        {/if}
        <span class="account-name"><bdi dir="auto">{displayName || (locale === 'en' ? 'Account' : 'حساب')}</bdi></span>
      </a>
    {:else}
      <a class="header-account" href="/auth">{locale === 'en' ? 'Sign in' : 'ورود'}</a>
    {/if}
  </div>
</header>

<style>
  .header-search-wrap{position:relative;min-width:0}
  .recent-search-panel{position:absolute;top:calc(100% + 4px);inset-inline-start:0;min-width:100%;max-width:340px;background:var(--surface-2);display:grid;z-index:40}
  .recent-search-head{display:flex;align-items:center;justify-content:space-between;gap:var(--s2);padding:6px 10px 2px}
  .recent-search-clear{background:none;color:var(--w-56);font-size:var(--fs-cap);cursor:pointer;padding:2px 4px}
  .recent-search-clear:hover{color:var(--accent)}
  .recent-search-item{display:flex;align-items:center;gap:6px;padding:7px 10px;color:var(--ink);text-decoration:none;font-size:var(--fs-meta);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .recent-search-item:hover,.recent-search-item:focus-visible{background:var(--surface-3);color:var(--accent)}
  .live-search-panel{gap:0;padding:4px 0;max-width:420px}
  .live-search-item{display:flex;align-items:center;gap:8px;padding:6px 10px;color:var(--ink);text-decoration:none;min-width:0}
  .live-search-item:hover,.live-search-item:focus-visible{background:var(--surface-3);color:var(--accent)}
  .live-search-cover{flex:none;width:28px;height:42px;object-fit:cover;background:var(--surface-3)}
  .live-search-blank{display:grid;place-items:center;font-family:var(--face-display);font-weight:800;color:var(--accent)}
  .live-search-title{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:var(--fs-meta)}
  .live-search-kind{flex:none;font-size:var(--fs-cap);color:var(--w-56)}
  .live-search-all{display:flex;align-items:center;justify-content:center;padding:8px 10px;font-size:var(--fs-cap);color:var(--accent);text-decoration:none}
  .live-search-all:hover{background:var(--surface-3)}
  .live-search-empty{padding:10px;font-size:var(--fs-cap);color:var(--w-56)}
  @media (hover:none) and (pointer:coarse){
    .recent-search-panel{display:none}
  }
</style>
