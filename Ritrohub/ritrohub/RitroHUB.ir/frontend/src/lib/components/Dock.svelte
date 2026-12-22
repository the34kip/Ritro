<script lang="ts">
  /**
   * Release 104: one five-tile dock for desktop and phone.
   * Home, downloads, search, library, more. The more popover holds the sections that do not fit on the dock:
   * guides, submit, bot, about, rules, support, tags and the panel for staff. Every glyph is a pixel icon.
   * On desktop the dock is the vertical bar on the left; on a phone it is the bottom bar.
   */
  import { page } from '$app/state';
  import { browser } from '$app/environment';
  import { afterNavigate } from '$app/navigation';

  type Viewer = { role?: string; username?: string } | null;
  type Tile = { key: string; href: string; label: string; labelEn: string; pixel: string };

  let { currentUser = null, locale = 'fa' }: { currentUser?: Viewer; locale?: 'fa' | 'en' } = $props();

  const TILES: Tile[] = [
    { key: 'home', href: '/', label: 'خانه', labelEn: 'Home', pixel: 'home' },
    { key: 'downloads', href: '/downloads', label: 'دانلود‌ها', labelEn: 'Downloads', pixel: 'download' },
    { key: 'search', href: '/downloads?focus=search', label: 'جست‌وجو', labelEn: 'Search', pixel: 'search' },
    { key: 'library', href: '/account/library', label: 'کتابخانه', labelEn: 'Library', pixel: 'bookmark' }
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

  function isActive(href: string): boolean {
    if (href === '/') return path === '/';
    if (href.startsWith('/downloads?focus=search')) return focusedSearch;
    if (href === '/downloads') return (path === '/downloads' || path.startsWith('/downloads/')) && !focusedSearch;
    if (href === '/account/library') return path === '/account/library';
    return path === href || path.startsWith(href + '/');
  }

  function labelOf(item: Tile) {
    return locale === 'en' ? item.labelEn : item.label;
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key === 'Escape') moreOpen = false;
  }

  function onDocClick(event: MouseEvent) {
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
    if (!browser || !moreOpen) return;
    window.addEventListener('keydown', onKeydown);
    window.addEventListener('click', onDocClick, true);
    return () => {
      window.removeEventListener('keydown', onKeydown);
      window.removeEventListener('click', onDocClick, true);
    };
  });
</script>

<aside class="dock" bind:this={dockEl} aria-label={locale === 'en' ? 'Main navigation' : 'منوی اصلی'}>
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
