<script lang="ts">
  /**
   * Steam-style site chrome (owner 2026-12-25 19:33): two tiers like the real Steam client.
   * Tier 1: 32px menu strip - brand, the small menu links (guides/submit/tags/about/rules/
   * support/bot) and the account chip on the far end.
   * Tier 2: 64px tab strip - back/forward, big tabs Store / Library / Downloads / App and
   * the username tab, plus the search field at the far end.
   * On a phone only tier 1 stays (brand + account) and the bottom dock carries navigation.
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
  let isStaff = $derived(Boolean(currentUser && ['content_admin', 'admin', 'owner'].includes(String(currentUser.role || ''))));

  let menuItems = $derived([
    { href: '/guides', fa: 'راهنما', en: 'Guides' },
    { href: '/submit', fa: 'افزودن مود', en: 'Add mod' },
    { href: '/tags', fa: 'برچسب‌ها', en: 'Tags' },
    { href: '/about', fa: 'درباره', en: 'About' },
    { href: '/rules', fa: 'قوانین', en: 'Rules' },
    { href: '/support', fa: 'پشتیبانی', en: 'Support' },
    { href: '/bot', fa: 'ربات', en: 'Bot' },
    ...(isStaff ? [{ href: '/admin', fa: 'پنل', en: 'Panel' }] : [])
  ]);

  const TABS = [
    { href: '/', fa: 'فروشگاه', en: 'STORE' },
    { href: '/account/library', fa: 'کتابخانه', en: 'LIBRARY' },
    { href: '/downloads', fa: 'دانلودها', en: 'DOWNLOADS' },
    { href: '/download', fa: 'دانلود اپ', en: 'APP' }
  ];

  function tabActive(href: string): boolean {
    const path = page.url.pathname;
    if (href === '/') return path === '/';
    if (href === '/downloads') return path === '/downloads' || (path.startsWith('/downloads/') && !path.startsWith('/downloads?focus'));
    if (href === '/download') return path === '/download' || path.startsWith('/download/');
    return path === href || path.startsWith(href + '/');
  }

  function goBack() { if (typeof window !== 'undefined') window.history.back(); }
  function goForward() { if (typeof window !== 'undefined') window.history.forward(); }

  let qValue = $state('');
  let searchFocused = $state(false);
  let recentSearches = $state<string[]>([]);
  let searchWrap: HTMLDivElement | undefined = $state();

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
  <div class="header-bar">
    <a class="brand" href="/" aria-label={locale === 'en' ? 'RitroHub — Home' : 'ریتروهاب — خانه'}>
      <picture>
        <source srcset="/assets/brand/ritrohub-cat.webp?v=4" type="image/webp" />
        <img class="brand-mark" src="/assets/brand/ritrohub-cat.png?v=4" alt="" width="32" height="32" decoding="async" />
      </picture>
      <picture>
        <source srcset="/assets/brand/ritrohub-logo.webp?v=4" type="image/webp" />
        <img class="brand-wordmark" src="/assets/brand/ritrohub-logo.png?v=4" alt="ریتروهاب" width="519" height="161" decoding="async" />
      </picture>
    </a>

    <nav class="header-menu" aria-label={locale === 'en' ? 'Menu' : 'منوی بالا'}>
      {#each menuItems as item (item.href)}
        <a class="header-menu-link" href={item.href} aria-current={page.url.pathname === item.href || page.url.pathname.startsWith(item.href + '/') ? 'page' : undefined}>
          {locale === 'en' ? item.en : item.fa}
        </a>
      {/each}
    </nav>

    <div class="header-bar-end">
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
  </div>

  <div class="header-tabs">
    <div class="header-tabs-inner">
      <button class="nav-arrow" type="button" onclick={goBack} aria-label={locale === 'en' ? 'Back' : 'عقب'} title={locale === 'en' ? 'Back' : 'عقب'}>
        <img class="px-icon" src="/assets/icons/pixel/chevron-right.png" width="18" height="18" alt="" aria-hidden="true" />
      </button>
      <button class="nav-arrow" type="button" onclick={goForward} aria-label={locale === 'en' ? 'Forward' : 'جلو'} title={locale === 'en' ? 'Forward' : 'جلو'}>
        <img class="px-icon" src="/assets/icons/pixel/chevron-left.png" width="18" height="18" alt="" aria-hidden="true" />
      </button>
      {#each TABS as tab (tab.href)}
        <a class="steam-tab" class:is-active={tabActive(tab.href)} href={tab.href} aria-current={tabActive(tab.href) ? 'page' : undefined}>
          {locale === 'en' ? tab.en : tab.fa}
        </a>
      {/each}
      <a class="steam-tab steam-tab-user" class:is-active={isAccount && !page.url.pathname.startsWith('/account/library')}
         href={currentUser ? '/account' : '/auth'} aria-current={isAccount ? 'page' : undefined}>
        <bdi dir="auto">{currentUser ? (displayName || (locale === 'en' ? 'Account' : 'حساب')) : (locale === 'en' ? 'Sign in' : 'ورود')}</bdi>
      </a>

      {#if showSearch}
      <div class="header-search-wrap" bind:this={searchWrap}>
        <form class="header-search" method="GET" action="/downloads" role="search" onsubmit={submitSearch}>
          <span class="search-glyph"><img decoding="async" class="px-icon" src="/assets/icons/pixel/search.png" width="16" height="16" alt="" aria-hidden="true" /></span>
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
                <img decoding="async" class="px-icon" src="/assets/icons/pixel/search.png" width="12" height="12" alt="" aria-hidden="true" />
                <bdi dir="auto">{term}</bdi>
              </a>
            {/each}
          </div>
        {/if}
      </div>
      {/if}
    </div>
  </div>
</header>

<style>
  .site-header{background:var(--paper);border-bottom:1px solid var(--c-line,#1a1a1a)}
  .site-header.is-scrolled{background:var(--paper)}
  .header-bar{max-width:var(--content);margin:0 auto;min-height:34px;padding:0 var(--gutter);display:flex;align-items:center;gap:var(--s4)}
  .brand{min-height:0}
  .brand-mark{width:22px;height:22px;object-fit:contain}
  .brand-wordmark{height:17px;max-width:120px}
  .header-menu{display:flex;align-items:center;gap:2px;min-width:0;overflow:hidden}
  .header-menu-link{display:inline-flex;align-items:center;min-height:28px;padding:0 8px;font-size:12.5px;color:var(--w-56);white-space:nowrap}
  .header-menu-link:hover,.header-menu-link[aria-current="page"]{color:var(--ink)}
  .header-bar-end{margin-inline-start:auto;display:flex;align-items:center}
  .header-account{min-height:26px;padding:0 8px;font-size:12px;background:transparent;gap:6px}
  .header-account:hover{background:var(--surface-3)}
  .account-avatar{width:20px;height:20px;font-size:10px}
  .header-tabs{background:var(--surface-2);border-top:1px solid var(--c-line,#1a1a1a);border-bottom:1px solid var(--c-line,#1a1a1a)}
  .header-tabs-inner{max-width:var(--content);margin:0 auto;height:64px;padding:0 var(--gutter);display:flex;align-items:center;gap:4px}
  .nav-arrow{width:36px;height:44px;display:grid;place-items:center;background:transparent;color:var(--w-56);flex:none}
  .nav-arrow:hover{color:var(--ink);background:var(--surface-3)}
  .nav-arrow .px-icon{width:18px;height:18px;opacity:.72;filter:grayscale(1) brightness(1.7)}
  .steam-tab{position:relative;display:inline-flex;align-items:center;height:64px;padding:0 14px;font-family:var(--face-display);font-size:20px;font-weight:700;color:var(--w-56);white-space:nowrap}
  .steam-tab:hover{color:var(--ink)}
  .steam-tab.is-active{color:var(--ink)}
  .steam-tab.is-active:after{content:"";position:absolute;inset-inline:12px;bottom:0;height:3px;background:var(--accent)}
  .steam-tab-user{color:var(--text)}
  .header-search-wrap{position:relative;min-width:180px;max-width:320px;flex:1 1 240px;margin-inline-start:auto}
  .header-search{max-width:none;margin:0}
  .header-search input{height:36px}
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
  @media (max-width:1000px){.header-menu-link:nth-child(n+5){display:none}}
  @media (hover:hover) and (pointer:fine){
    :global(.site-shell){--header-h:98px}
    :global(.site-shell) > :global(.dock){display:none!important}
    :global(.site-shell) :global(main){padding-left:0!important}
    :global(html){scroll-padding-top:114px}
  }
  @media (hover:none) and (pointer:coarse){
    .header-bar{min-height:56px;padding-inline:12px;gap:var(--s2)}
    .header-menu{display:none}
    .header-tabs{display:none}
    .brand-mark{width:28px;height:28px}
    .brand-wordmark{height:26px;max-width:150px}
    .header-account{background:var(--surface-2);min-height:40px;padding:0 10px;font-size:var(--fs-meta)}
    .account-avatar{width:24px;height:24px}
    .recent-search-panel{display:none}
  }
</style>
