<script lang="ts">
  /** /m/me — profile summary laid out like the Steam mobile community profile:
   * banner + square avatar, name, 2-column stat tiles, menu rows, PWA install and logout. */
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { api, safeMediaUrl } from '$lib/api';
  import { page } from '$app/state';

  type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };
  let state = $state<any>(null);
  let wallet = $state<any>(null);
  let libraryCount = $state<number | null>(null);
  let loading = $state(true);
  let error = $state('');
  let busy = $state('');
  let promptEvent: InstallEvent | null = null;
  let canInstall = $state(false);
  let installed = $state(false);
  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let displayName = $derived(currentUser ? String(currentUser.display_name || currentUser.username || 'کاربر') : '');
  let avatar = $derived(currentUser ? safeMediaUrl(currentUser.avatar_url) : '');
  let initial = $derived((displayName || 'R').trim().slice(0, 1).toUpperCase() || 'R');
  let friendCount = $derived(Number((state?.friends || []).length) || 0);
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  async function load() {
    if (!currentUser) { loading = false; return; }
    try {
      const [s, w, lib] = await Promise.all([
        api<any>('/api/launcher/social/state').catch(() => null),
        api<any>('/api/shop/wallet').catch(() => null),
        api<any>('/api/launcher/library').catch(() => null)
      ]);
      state = s; wallet = w;
      libraryCount = lib ? Number(lib.total ?? (lib.items || []).length) : null;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اطلاعات حساب دریافت نشد';
    } finally { loading = false; }
  }

  onMount(() => {
    load();
    if (!browser) return;
    const onBefore = (event: Event) => { event.preventDefault(); promptEvent = event as InstallEvent; canInstall = true; };
    const onInstalled = () => { installed = true; canInstall = false; promptEvent = null; };
    window.addEventListener('beforeinstallprompt', onBefore);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onBefore);
      window.removeEventListener('appinstalled', onInstalled);
    };
  });

  async function installApp() {
    if (!promptEvent) return;
    try { await promptEvent.prompt(); } catch {}
    canInstall = false;
    promptEvent = null;
  }

  async function logout() {
    if (busy) return;
    busy = 'logout'; error = '';
    try {
      await api('/api/auth/logout', { method: 'POST' });
      if (browser) location.href = '/m';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'خروج انجام نشد';
    } finally { busy = ''; }
  }
</script>

{#if !currentUser}
  <section class="m-header">
    <span class="m-eyebrow">حساب</span>
    <h1 class="m-h1">پروفایل</h1>
  </section>
  <div class="m-login">
    <p class="m-sub">برای دیدن حسابت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else}
  <section class="m-profile-head">
    <div class="m-profile-banner"></div>
    <div class="m-profile-id">
      <span class="m-avatar xl m-profile-avatar">{#if avatar}<img src={avatar} alt="" />{:else}{initial}{/if}</span>
      <span class="m-profile-name">
        <span class="m-name">{displayName}</span>
        <span class="m-meta">@{currentUser.username || ''}</span>
        {#if currentUser.role && currentUser.role !== 'user'}<span class="m-badge" style="width:max-content">{currentUser.role === 'owner' ? 'مالک' : 'مدیر'}</span>{/if}
      </span>
    </div>
    {#if state?.friend_code}
      <div class="m-row" style="padding:0 14px 12px">
        <span class="m-muted">کد دوستی</span>
        <bdi dir="ltr" class="m-name">{state.friend_code}</bdi>
      </div>
    {/if}
  </section>

  {#if error}<p class="m-error" style="padding:12px 14px 0" role="alert">{error}</p>{/if}

  <div class="m-stats" style="padding-top:2px">
    <div class="m-stat">
      <span class="m-stat-label">بازی‌های ثبت‌شده</span>
      <span class="m-stat-value">{libraryCount === null ? '—' : fa(libraryCount)}</span>
    </div>
    <div class="m-stat">
      <span class="m-stat-label">دوستان</span>
      <span class="m-stat-value">{state ? fa(friendCount) : '—'}</span>
    </div>
    <div class="m-stat">
      <span class="m-stat-label">کیف RP</span>
      <span class="m-stat-value">
        {#if wallet}<bdi dir="ltr">{fa(wallet.balance_rp)}</bdi> RP{:else}—{/if}
      </span>
    </div>
    <div class="m-stat">
      <span class="m-stat-label">حساب</span>
      <span class="m-stat-value" style="font-size:14px">{displayName}</span>
    </div>
  </div>

  {#if loading}<p class="m-muted" style="padding:12px 14px 0">در حال خواندن حساب...</p>{/if}

  <section class="m-sec">
    <h2 class="m-sec-title">حساب من</h2>
    <nav class="m-menu-list">
      <a class="m-menu-row" href="/m/shop">
        <img src="/assets/icons/pixel/star.png" width="20" height="20" alt="" />
        <span class="m-menu-label">فروشگاه RP</span>
        <span class="m-menu-arrow">&#8249;</span>
      </a>
      <a class="m-menu-row" href="/m/games">
        <img src="/assets/icons/pixel/library.png" width="20" height="20" alt="" />
        <span class="m-menu-label">کتابخانه بازی‌ها</span>
        <span class="m-menu-arrow">&#8249;</span>
      </a>
      <a class="m-menu-row" href="/m/friends">
        <img src="/assets/icons/pixel/users.png" width="20" height="20" alt="" />
        <span class="m-menu-label">دوستان و چت</span>
        <span class="m-menu-arrow">&#8249;</span>
      </a>
      <a class="m-menu-row" href="/account">
        <img src="/assets/icons/pixel/shield.png" width="20" height="20" alt="" />
        <span class="m-menu-label">صفحه حساب در سایت</span>
        <span class="m-menu-arrow">&#8249;</span>
      </a>
    </nav>
  </section>

  <section class="m-sec">
    <h2 class="m-sec-title">برنامه موبایل</h2>
    <div class="m-card" style="margin:0">
      <p class="m-sub">این صفحه یک وب‌اپ قابل نصبه: از منوی مرورگر «افزودن به صفحه اصلی» را بزن یا دکمه زیر را. لانچر ویندوز از صفحه دانلود در دسترس است.</p>
      {#if canInstall && !installed}
        <button class="m-btn" type="button" onclick={installApp}>نصب برنامه روی گوشی</button>
      {:else if installed}
        <p class="m-ok">برنامه نصب شد.</p>
      {/if}
      <a class="m-btn ghost" href="/download">دانلود لانچر ویندوز</a>
    </div>
  </section>

  <div class="m-sec">
    <button class="m-btn danger" type="button" onclick={logout} disabled={busy === 'logout'}>خروج از حساب</button>
  </div>
{/if}
