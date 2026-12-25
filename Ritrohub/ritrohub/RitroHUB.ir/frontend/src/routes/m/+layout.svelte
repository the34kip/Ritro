<script lang="ts">
  /**
   * Ritro Mobile shell (/m) — rebuilt 2026-12-26 from the Steam mobile references
   * (docs/steam-mobile-ref): a flat Steam-style top bar (hamburger, brand, search, avatar),
   * a 5-tab bottom bar with icons, a slide-in drawer, full RTL and OLED black.
   * No site header, footer or dock; /m never offers game file downloads.
   */
  import '../../mobile.css';
  import { page } from '$app/state';
  import { afterNavigate } from '$app/navigation';
  import { onMount } from 'svelte';
  import { api, safeMediaUrl } from '$lib/api';

  let { children } = $props();

  const TABS = [
    { key: 'home', href: '/m', label: 'خانه', icon: 'home' },
    { key: 'games', href: '/m/games', label: 'کتابخانه', icon: 'library' },
    { key: 'friends', href: '/m/friends', label: 'دوستان', icon: 'users' },
    { key: 'shop', href: '/m/shop', label: 'فروشگاه', icon: 'star' },
    { key: 'me', href: '/m/me', label: 'پروفایل', icon: 'user' }
  ];

  const MENU_MAIN = [
    { href: '/m', label: 'خانه', icon: 'home' },
    { href: '/m/games', label: 'کتابخانه', icon: 'library' },
    { href: '/m/friends', label: 'دوستان و چت', icon: 'users' },
    { href: '/m/shop', label: 'فروشگاه RP', icon: 'star' },
    { href: '/m/minecraft', label: 'ماینکرفت', icon: 'gamepad' },
    { href: '/m/lan', label: 'LAN مجازی', icon: 'puzzle' },
    { href: '/m/me', label: 'پروفایل', icon: 'user' }
  ];

  const MENU_MORE = [
    { href: '/account', label: 'حساب در سایت', icon: 'shield' },
    { href: '/download', label: 'لانچر ویندوز', icon: 'download' },
    { href: '/support', label: 'پشتیبانی', icon: 'question' },
    { href: '/rules', label: 'قوانین', icon: 'book' },
    { href: '/', label: 'سایت کامل ریترو', icon: 'external' }
  ];

  let open = $state(false);
  let loggingOut = $state(false);
  let path = $derived(page.url.pathname);
  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let displayName = $derived(currentUser ? String(currentUser.display_name || currentUser.username || '') : '');
  let avatar = $derived(currentUser ? safeMediaUrl((currentUser as any).avatar_url) : '');
  let initial = $derived((displayName || 'R').trim().slice(0, 1).toUpperCase());
  let chatMode = $derived(path.startsWith('/m/chat'));

  function tabActive(key: string, href: string): boolean {
    if (href === '/m') return path === '/m' || path === '/m/';
    if (key === 'games') return path.startsWith('/m/games') || path.startsWith('/m/game/');
    if (key === 'friends') return path.startsWith('/m/friends') || path.startsWith('/m/chat') || path.startsWith('/m/lan');
    return path === href || path.startsWith(href + '/');
  }

  function menuActive(href: string): boolean {
    if (href === '/m') return path === '/m' || path === '/m/';
    return path === href || path.startsWith(href + '/');
  }

  async function logout() {
    if (loggingOut) return;
    loggingOut = true;
    try {
      await api('/api/auth/logout', { method: 'POST' });
      if (typeof window !== 'undefined') location.href = '/m';
    } catch {
      loggingOut = false;
    }
  }

  afterNavigate(() => { open = false; });

  // Swap the PWA manifest while inside /m and keep the page on OLED black.
  onMount(() => {
    const link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
    const original = link?.getAttribute('href') ?? '/manifest.webmanifest';
    if (link) link.setAttribute('href', '/manifest-mobile.webmanifest');
    const prevBodyBg = document.body.style.background;
    document.body.style.background = '#000';
    return () => {
      if (link) link.setAttribute('href', original);
      document.body.style.background = prevBodyBg;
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

<div class="m-shell" class:chat={chatMode} dir="rtl" lang="fa">
  <header class="m-top">
    <div class="m-topbar">
      <button class="m-icon-btn" type="button" onclick={() => (open = true)} aria-label="منو">
        <img src="/assets/icons/pixel/menu.png" width="22" height="22" alt="" />
      </button>
      <a class="m-brand" href="/m">
        <img src="/assets/brand/website/ritrohub-tile-48.png?v=4" width="26" height="26" alt="" />
        <span>ریترو</span>
      </a>
      <div class="m-top-actions">
        <a class="m-icon-btn" href="/m/search" aria-label="جستجو">
          <img src="/assets/icons/pixel/search.png" width="21" height="21" alt="" />
        </a>
        <a class="m-top-avatar" href={currentUser ? '/m/me' : '/auth'} aria-label={currentUser ? 'پروفایل' : 'ورود'}>
          {#if avatar}<img src={avatar} alt="" />{:else if currentUser}{initial}{:else}<img src="/assets/icons/pixel/user.png" width="18" height="18" alt="" />{/if}
        </a>
      </div>
    </div>
  </header>

  <main class="m-content">{@render children()}</main>

  <nav class="m-tabbar" aria-label="ناوبری موبایل">
    {#each TABS as tab (tab.key)}
      <a class="m-tab" class:active={tabActive(tab.key, tab.href)} href={tab.href}
         aria-current={tabActive(tab.key, tab.href) ? 'page' : undefined}>
        <img src={`/assets/icons/pixel/${tab.icon}.png`} width="22" height="22" alt="" />
        <span>{tab.label}</span>
      </a>
    {/each}
  </nav>

  {#if open}
    <button class="m-drawer-overlay" type="button" aria-label="بستن منو" onclick={() => (open = false)}></button>
  {/if}
  <aside class="m-drawer" class:open aria-label="منوی ریترو" aria-hidden={!open}>
    <div class="m-drawer-head">
      <a class="m-brand" href="/m">
        <img src="/assets/brand/website/ritrohub-tile-48.png?v=4" width="24" height="24" alt="" />
        <span>ریترو</span>
      </a>
      <button class="m-icon-btn" type="button" onclick={() => (open = false)} aria-label="بستن">
        <img src="/assets/icons/pixel/x.png" width="20" height="20" alt="" />
      </button>
    </div>

    {#if currentUser}
      <a class="m-drawer-user" href="/m/me">
        <span class="m-avatar lg">{#if avatar}<img src={avatar} alt="" />{:else}{initial}{/if}</span>
        <span class="m-row-info">
          <span class="m-name">{displayName || 'حساب من'}</span>
          <span class="m-meta">@{currentUser.username || ''}</span>
        </span>
      </a>
    {:else}
      <div class="m-drawer-user">
        <span class="m-avatar lg"><img src="/assets/icons/pixel/user.png" width="22" height="22" alt="" /></span>
        <span class="m-row-info">
          <span class="m-name">وارد نشده‌ای</span>
          <a class="m-meta" href="/auth" style="color:var(--m-accent)">ورود به حساب</a>
        </span>
      </div>
    {/if}

    <div class="m-drawer-sep"></div>
    <nav class="m-menu-list" aria-label="بخش‌ها">
      {#each MENU_MAIN as item (item.href)}
        <a class="m-drawer-item" class:on={menuActive(item.href)} href={item.href}>
          <img src={`/assets/icons/pixel/${item.icon}.png`} width="20" height="20" alt="" />
          <span>{item.label}</span>
        </a>
      {/each}
    </nav>
    <div class="m-drawer-sep"></div>
    <nav class="m-menu-list" aria-label="بیشتر">
      {#each MENU_MORE as item (item.href)}
        <a class="m-drawer-item" href={item.href}>
          <img src={`/assets/icons/pixel/${item.icon}.png`} width="20" height="20" alt="" />
          <span>{item.label}</span>
        </a>
      {/each}
    </nav>

    <div class="m-drawer-foot">
      {#if currentUser}
        <button class="m-btn ghost" type="button" onclick={logout} disabled={loggingOut}>
          <img src="/assets/icons/pixel/logout.png" width="18" height="18" alt="" />
          خروج از حساب
        </button>
      {:else}
        <a class="m-btn" href="/auth">ورود به حساب</a>
      {/if}
      <p class="m-drawer-note">نسخه موبایل برای دیدن بازی‌ها، حساب، دوستان، چت، LAN مجازی و فروشگاه RP است. بازی را روی گوشی خودت نصب می‌کنی؛ اینجا فایل بازی دانلود نمی‌شود.</p>
    </div>
  </aside>
</div>
