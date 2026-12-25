<script lang="ts">
  /** /m/me — profile summary (social state + RP wallet + library count), PWA install and logout. */
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { api } from '$lib/api';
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
  let avatar = $derived(currentUser ? String(currentUser.avatar_url || '') : '');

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

  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');
</script>

<h1 class="m-title">پروفایل</h1>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن حسابت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else}
  {#if error}<p class="m-error" role="alert">{error}</p>{/if}
  <section class="m-card">
    <div class="m-person-info">
      <span class="m-avatar">{#if avatar}<img src={avatar} alt="" />{:else}{displayName.slice(0, 1).toUpperCase()}{/if}</span>
      <div>
        <div class="m-name">{displayName}</div>
        <div class="m-meta">@{currentUser.username || ''}</div>
      </div>
    </div>
    {#if state?.friend_code}
      <div class="m-row">
        <span class="m-muted">کد دوستی</span>
        <bdi dir="ltr" class="m-name">{state.friend_code}</bdi>
      </div>
    {/if}
    {#if wallet}
      <div class="m-row">
        <span class="m-muted">کیف RP</span>
        <span class="m-price">{fa(wallet.balance_rp)} RP</span>
      </div>
    {/if}
    {#if libraryCount !== null}
      <div class="m-row">
        <span class="m-muted">بازی های ثبت شده</span>
        <span class="m-price">{fa(libraryCount)}</span>
      </div>
    {/if}
    {#if loading}<p class="m-muted">در حال خواندن حساب...</p>{/if}
  </section>

  <div class="m-actions">
    <a class="m-btn" href="/m/shop">فروشگاه RP</a>
    <a class="m-btn ghost" href="/m/games">کتابخانه بازی ها</a>
  </div>

  <section class="m-card">
    <h2 class="m-title" style="font-size:16px">نصب نسخه موبایل</h2>
    <p class="m-sub">این صفحه یک وب اپ قابل نصبه: از منوی مرورگر «افزودن به صفحه اصلی» را بزن یا دکمه زیر را. لانچر ویندوز از صفحه دانلود در دسترس است.</p>
    {#if canInstall && !installed}
      <button class="m-btn" onclick={installApp}>نصب برنامه روی گوشی</button>
    {:else if installed}
      <p class="m-ok">برنامه نصب شد.</p>
    {/if}
    <a class="m-btn ghost" href="/download">دانلود لانچر ویندوز</a>
  </section>

  <button class="m-btn ghost" onclick={logout} disabled={busy === 'logout'}>خروج از حساب</button>
{/if}
