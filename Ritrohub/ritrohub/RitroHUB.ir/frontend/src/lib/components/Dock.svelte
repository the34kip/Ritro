<script lang="ts">
  /**
   * Release 119: the dock.
   *
   * Desktop is the APEX side rail: one long, narrow vertical bar down the left edge (subtle
   * surface step, no border), the pixel brand at the top, a search icon and the panel icon,
   * then every section as a flat icon+text row. The active row is marked with four corner
   * brackets and its shortcut key badge; the other rows carry no box. Keyboard: 1–9/0 jump
   * to the sections, / runs a search, P opens the panel for staff.
   *
   * Phone keeps the five-tile bottom bar exactly as before (home, downloads, search, library,
   * more) with the more popover for the remaining sections. Every glyph is a pixel icon.
   */
  import { page } from '$app/state';
  import { browser } from '$app/environment';
  import { afterNavigate, goto } from '$app/navigation';

  type Viewer = { role?: string; username?: string } | null;
  type Tile = { key: string; href: string; label: string; labelEn: string; pixel: string; shortcut?: string };

  let { currentUser = null, locale = 'fa' }: { currentUser?: Viewer; locale?: 'fa' | 'en' } = $props();

  // Phone bottom bar: five tiles.
  const TILES: Tile[] = [
    { key: 'home', href: '/', label: 'خانه', labelEn: 'Home', pixel: 'home' },
    { key: 'downloads', href: '/downloads', label: 'دانلود‌ها', labelEn: 'Downloads', pixel: 'download' },
    { key: 'search', href: '/downloads?focus=search', label: 'جست‌وجو', labelEn: 'Search', pixel: 'search' },
    { key: 'library', href: '/account/library', label: 'کتابخانه', labelEn: 'Library', pixel: 'bookmark' }
  ];

  // Desktop side rail: every section as one icon+text row, with its shortcut key.
  const RAIL: Tile[] = [
    { key: 'home', href: '/', label: 'خانه', labelEn: 'Home', pixel: 'home', shortcut: '1' },
    { key: 'downloads', href: '/downloads', label: 'دانلود‌ها', labelEn: 'Downloads', pixel: 'download', shortcut: '2' },
    { key: 'library', href: '/account/library', label: 'کتابخانه', labelEn: 'Library', pixel: 'bookmark', shortcut: '3' },
    { key: 'launcher', href: '/download', label: 'دانلود لانچر', labelEn: 'Launcher', pixel: 'download', shortcut: '4' },
    { key: 'guides', href: '/guides', label: 'راهنما', labelEn: 'Guides', pixel: 'book', shortcut: '5' },
    { key: 'submit', href: '/submit', label: 'ارسال مطلب', labelEn: 'Submit', pixel: 'submit', shortcut: '6' },
    { key: 'bot', href: '/bot', label: 'ربات', labelEn: 'Bot', pixel: 'bot', shortcut: '7' },
    { key: 'tags', href: '/tags', label: 'برچسب‌ها', labelEn: 'Tags', pixel: 'tag', shortcut: '8' },
    { key: 'support', href: '/support', label: 'پشتیبانی', labelEn: 'Support', pixel: 'comment', shortcut: '9' },
    { key: 'about', href: '/about', label: 'درباره', labelEn: 'About', pixel: 'question', shortcut: '0' },
    { key: 'rules', href: '/rules', label: 'قوانین', labelEn: 'Rules', pixel: 'flag' }
  ];

  let isStaff = $derived(Boolean(currentUser && ['content_admin', 'admin', 'owner'].includes(String(currentUser.role || ''))));
  let moreItems = $derived<Tile[]>([
    { key: 'launcher', href: '/download', label: 'دانلود لانچر', labelEn: 'Launcher', pixel: 'download' },
    { key: 'guides', href: '/guides', label: 'راهنما', labelEn: 'Guides', pixel: 'book' },
    { key: 'submit', href: '/submit', label: 'ارسال مطلب', labelEn: 'Submit', pixel: 'submit' },
    { key: 'bot', href: '/bot', label: 'ربات', labelEn: 'Bot', pixel: 'bot' },
    { key: 'about', href: '/about', label: 'درباره', labelEn: 'About', pixel: 'question' },
    { key: 'rules', href: '/rules', label: 'قوانین', labelEn: 'Rules', pixel: 'flag' },
    { key: 'support', href: '/support', label: 'پشتیبانی', labelEn: 'Support', pixel: 'comment' },
    { key: 'tags', href: '/tags', label: 'برچسب‌ها', labelEn: 'Tags', pixel: 'tag' },
    ...(isStaff ? [{ key: 'admin', href: '/admin', label: 'پنل', labelEn: 'Panel', pixel: 'panel' }] : [])
  ].slice(0, 9));

  let moreOpen = $state(false);
  let dockEl = $state<HTMLElement | null>(null);
  const path = $derived(page.url.pathname);
  const focusedSearch = $derived(path === '/downloads' && ['search', '1', ''].includes(page.url.searchParams.get('focus') ?? 'x'));
  const inPanel = $derived(path === '/admin' || path.startsWith('/admin/'));

  function isActive(href: string): boolean {
    if (href === '/') return path === '/';
    if (href.startsWith('/downloads?focus=search')) return focusedSearch;
    if (href === '/downloads') return (path === '/downloads' || path.startsWith('/downloads/')) && !focusedSearch;
    if (href === '/account/library') return path === '/account/library';
    if (href === '/download') return path === '/download';
    return path === href || path.startsWith(href + '/');
  }

  function labelOf(item: Tile) {
    return locale === 'en' ? item.labelEn : item.label;
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key === 'Escape') {
      moreOpen = false;
      return;
    }
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target as HTMLElement | null;
    if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return;
    if (event.key === '/') {
      event.preventDefault();
      goto('/downloads?focus=search');
      return;
    }
    if (event.key === 'p' || event.key === 'P') {
      if (isStaff) {
        event.preventDefault();
        goto('/admin');
      }
      return;
    }
    const item = RAIL.find((row) => row.shortcut === event.key);
    if (item) {
      event.preventDefault();
      goto(item.href);
    }
  }

  function onDocClick(event: MouseEvent) {
    if (!moreOpen) return;
    if (!dockEl || !(event.target instanceof Node)) return;
    if (!dockEl.contains(event.target)) moreOpen = false;
  }

  afterNavigate(() => {
    moreOpen = false;
    if (browser && focusedSearch) {
      queueMicrotask(() => {
        const input = document.querySelector<HTMLInputElement>('.filter-q, .header-search input');
        input?.focus();
        input?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    }
  });

  $effect(() => {
    if (!browser) return;
    window.addEventListener('keydown', onKeydown);
    window.addEventListener('click', onDocClick, true);
    return () => {
      window.removeEventListener('keydown', onKeydown);
      window.removeEventListener('click', onDocClick, true);
    };
  });
</script>

<aside class="dock" bind:this={dockEl} aria-label={locale === 'en' ? 'Main navigation' : 'منوی اصلی'}>
  <!-- Desktop: APEX side rail -->
  <div class="dock-rail">
    <a class="dock-logo" href="/" aria-label={locale === 'en' ? 'Ritrohub — Home' : 'ریتروهاب — خانه'} title={locale === 'en' ? 'Ritrohub' : 'ریتروهاب'}>
      <img decoding="async" src="/assets/brand/ritrohub-cat.png?v=4" width="34" height="34" alt="" aria-hidden="true" style="image-rendering:pixelated" />
    </a>
    <div class="dock-quick">
      <a class="dock-quick-btn" class:is-active={focusedSearch} href="/downloads?focus=search"
         aria-label={locale === 'en' ? 'Search' : 'جست‌وجو'} title={locale === 'en' ? 'Search (/)' : 'جست‌وجو (/)'}>
        <img decoding="async" class="px-icon" src="/assets/icons/pixel/search.png" width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        <span class="dock-key" aria-hidden="true">/</span>
      </a>
      {#if isStaff}
        <a class="dock-quick-btn" class:is-active={inPanel} href="/admin"
           aria-label={locale === 'en' ? 'Panel' : 'پنل'} title={locale === 'en' ? 'Panel (P)' : 'پنل (P)'}>
          <img decoding="async" class="px-icon" src="/assets/icons/pixel/panel.png" width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
          <span class="dock-key" aria-hidden="true">P</span>
        </a>
      {/if}
    </div>

    <nav class="dock-nav" aria-label={locale === 'en' ? 'Main navigation' : 'منوی اصلی'}>
      {#each RAIL as item (item.key)}
        <a class="dock-tile" class:is-active={isActive(item.href)} href={item.href}
           title={item.shortcut ? `${labelOf(item)} (${item.shortcut})` : labelOf(item)}
           aria-current={isActive(item.href) ? 'page' : undefined}>
          <span class="dock-ico">
            <img decoding="async" class="px-icon" src={`/assets/icons/pixel/${item.pixel}.png`} width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
          </span>
          <span class="dock-label">{labelOf(item)}</span>
          {#if item.shortcut}<span class="dock-key" aria-hidden="true">{item.shortcut}</span>{/if}
        </a>
      {/each}
    </nav>
  </div>

  <!-- Phone: the bottom bar (unchanged) -->
  <nav class="dock-list" aria-label={locale === 'en' ? 'Main navigation' : 'منوی اصلی'}>
    {#each TILES as item (item.key)}
      <a class="dock-tile" class:is-active={isActive(item.href)} href={item.href}
         aria-label={labelOf(item)} title={labelOf(item)}
         aria-current={isActive(item.href) ? 'page' : undefined}>
        <span class="dock-ico">
          <img decoding="async" class="px-icon" src={`/assets/icons/pixel/${item.pixel}.png`} width="20" height="20" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </span>
        <span class="dock-label" aria-hidden="true">{labelOf(item)}</span>
      </a>
    {/each}
    <button class="dock-tile dock-more" class:is-open={moreOpen} class:is-active={moreOpen} type="button"
            aria-label={locale === 'en' ? 'More sections' : 'بخش‌های بیشتر'} title={locale === 'en' ? 'More' : 'بیشتر'}
            aria-expanded={moreOpen} aria-controls="dock-more" onclick={() => (moreOpen = !moreOpen)}>
      <span class="dock-ico">
        <img decoding="async" class="px-icon" src="/assets/icons/pixel/more.png" width="20" height="20" alt="" aria-hidden="true" style="image-rendering:pixelated" />
      </span>
      <span class="dock-label" aria-hidden="true">{locale === 'en' ? 'More' : 'بیشتر'}</span>
    </button>
  </nav>

  {#if moreOpen}
    <div class="dock-popover" id="dock-more" role="menu" aria-label={locale === 'en' ? 'More sections' : 'بخش‌های بیشتر'}>
      {#each moreItems as item (item.key)}
        <a class="dock-more-row" role="menuitem" href={item.href} class:is-active={isActive(item.href)}
           onclick={() => (moreOpen = false)}>
          <img decoding="async" class="px-icon" src={`/assets/icons/pixel/${item.pixel}.png`} width="18" height="18" alt="" aria-hidden="true" style="image-rendering:pixelated" />
          <span>{labelOf(item)}</span>
        </a>
      {/each}
    </div>
  {/if}
</aside>
