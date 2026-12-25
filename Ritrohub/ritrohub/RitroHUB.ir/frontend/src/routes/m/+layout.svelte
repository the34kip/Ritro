<script lang="ts">
  /**
   * Ritro Mobile shell (/m) — the phone-first PWA.
   * Top bar + 5-tab bottom bar (Home, Library, Friends, Shop, Profile), full RTL, no site
   * header/dock/footer. The whole /m tree is marked bare in the root layout, so nothing
   * from the desktop store (download listings, search) is rendered here.
   */
  import '../../mobile.css';
  import { page } from '$app/state';
  import { onMount } from 'svelte';

  let { children } = $props();

  const TABS = [
    { key: 'home', href: '/m', label: 'خانه', icon: 'home' },
    { key: 'games', href: '/m/games', label: 'کتابخانه', icon: 'library' },
    { key: 'friends', href: '/m/friends', label: 'دوستان', icon: 'users' },
    { key: 'shop', href: '/m/shop', label: 'فروشگاه', icon: 'star' },
    { key: 'me', href: '/m/me', label: 'پروفایل', icon: 'user' }
  ];

  let path = $derived(page.url.pathname);
  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let displayName = $derived(currentUser ? String(currentUser.display_name || currentUser.username || '') : '');

  function tabActive(key: string, href: string): boolean {
    if (href === '/m') return path === '/m' || path === '/m/';
    if (key === 'friends') return path.startsWith('/m/friends') || path.startsWith('/m/chat') || path.startsWith('/m/lan');
    return path === href || path.startsWith(href + '/');
  }

  // The site manifest starts at "/"; the mobile PWA manifest starts at "/m". Swap the
  // manifest link while the visitor is inside /m and put the site one back on leaving.
  onMount(() => {
    const link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
    const original = link?.getAttribute('href') ?? '/manifest.webmanifest';
    if (link) link.setAttribute('href', '/manifest-mobile.webmanifest');
    return () => {
      if (link) link.setAttribute('href', original);
    };
  });
</script>

<svelte:head>
  <title>ریترو موبایل</title>
  <meta name="theme-color" content="#000000" />
  <meta name="mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black" />
  <meta name="apple-mobile-web-app-title" content="ریترو" />
  <link rel="apple-touch-icon" sizes="180x180" href="/assets/brand/website/ritrohub-tile-180.png?v=4" />
</svelte:head>

<div class="m-shell" dir="rtl" lang="fa">
  <header class="m-top">
    <a class="m-brand" href="/m">
      <img src="/assets/brand/website/ritrohub-tile-48.png?v=4" width="32" height="32" alt="" />
      <span>ریترو</span>
    </a>
    {#if currentUser}
      <a class="m-top-link" href="/m/me">{displayName || 'حساب من'}</a>
    {:else}
      <a class="m-top-link" href="/auth">ورود</a>
    {/if}
  </header>

  <main class="m-content">{@render children()}</main>

  <nav class="m-tabbar" aria-label="ناوبری موبایل">
    {#each TABS as tab}
      <a class="m-tab" class:active={tabActive(tab.key, tab.href)} href={tab.href}
         aria-current={tabActive(tab.key, tab.href) ? 'page' : undefined}>
        <img src={`/assets/icons/pixel/${tab.icon}.png`} width="24" height="24" alt="" />
        <span>{tab.label}</span>
      </a>
    {/each}
  </nav>
</div>
