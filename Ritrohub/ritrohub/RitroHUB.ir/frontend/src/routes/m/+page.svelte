<script lang="ts">
  /**
   * /m — Ritro Mobile home. Reads the mobile bootstrap document (which sections exist
   * and which download routes are blocked) and the Minecraft status. No download
   * listings, feeds or files are fetched or shown here.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Section = { key: string; title: string; description: string; endpoints?: string[] };
  let boot = $state<any>(null);
  let minecraft = $state<any>(null);
  let error = $state('');
  let loading = $state(true);
  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let displayName = $derived(currentUser ? String(currentUser.display_name || currentUser.username || '') : '');

  const TILES = [
    { key: 'games', href: '/m/games', title: 'کتابخانه بازی ها', desc: 'بازی هایی که روی حساب و کامپیوترت ثبت شده', icon: 'library' },
    { key: 'friends', href: '/m/friends', title: 'دوستان و چت', desc: 'دوست ها، وضعیت بازی، پیام و دعوت', icon: 'users' },
    { key: 'shop', href: '/m/shop', title: 'فروشگاه RP', desc: 'کازمتیک، پس زمینه و کیف RP', icon: 'star' },
    { key: 'minecraft', href: '/m/minecraft', title: 'ماینکرفت', desc: 'سرور و نسخه موبایل ماینکرفت', icon: 'gamepad' },
    { key: 'lan', href: '/m/lan', title: 'LAN مجازی', desc: 'بازی با دوستان روی شبکه مجازی', icon: 'puzzle' },
    { key: 'me', href: '/m/me', title: 'پروفایل', desc: 'حساب، کیف RP و نصب برنامه', icon: 'user' }
  ];

  onMount(async () => {
    try {
      const [b, mc] = await Promise.all([
        api<any>('/api/mobile/bootstrap').catch(() => null),
        api<any>('/api/mobile/minecraft').catch(() => null)
      ]);
      boot = b;
      minecraft = mc;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اتصال به سرور برقرار نشد';
    } finally {
      loading = false;
    }
  });
</script>

<section class="m-card">
  {#if currentUser}
    <h1 class="m-title">سلام {displayName || 'رفیق'}</h1>
    <p class="m-sub">نسخه موبایل ریترو: دوست ها، چت و صدای گروهی، LAN مجازی، فروشگاه RP و کتابخانه حسابت. بازی ها را روی گوشی خودت نصب می کنی؛ اینجا محتوای دانلود بازی نیست.</p>
  {:else}
    <h1 class="m-title">ریترو موبایل</h1>
    <p class="m-sub">دوست ها، چت و صدای گروهی، LAN مجازی، فروشگاه RP و کتابخانه حسابت همه یک جا. برای دیدن حسابت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود با GitHub یا Steam</a>
  {/if}
</section>

{#if error}<p class="m-error" role="alert">{error}</p>{/if}
{#if loading}<p class="m-muted">در حال خواندن وضعیت...</p>{/if}

<h2 class="m-section-title">بخش ها</h2>
<div class="m-grid">
  {#each TILES as tile}
    <a class="m-tile" href={tile.href}>
      <img src={`/assets/icons/pixel/${tile.icon}.png`} width="32" height="32" alt="" />
      <span>
        <strong>{tile.title}</strong><br />
        <small>{tile.desc}</small>
      </span>
    </a>
  {/each}
</div>

{#if boot}
  <section class="m-card">
    <h2 class="m-title" style="font-size:16px">وضعیت اپ موبایل</h2>
    <p class="m-sub">نسخه بوت استرپ: {boot.version} — دانلود بازی در موبایل: {boot.downloads_allowed ? 'روشن' : 'خاموش'}</p>
    <p class="m-muted">بخش های فعال: {(boot.sections || []).map((s: Section) => s.title).join('، ')}</p>
  </section>
{/if}

{#if minecraft}
  <section class="m-card">
    <div class="m-row">
      <div>
        <h2 class="m-title" style="font-size:16px">سرور ماینکرفت</h2>
        <p class="m-sub">
          {#if minecraft.enabled}
            <bdi dir="ltr">{minecraft.server_host}{minecraft.server_port ? ':' + minecraft.server_port : ''}</bdi>
            {minecraft.server_version ? ` — نسخه ${minecraft.server_version}` : ''}
          {:else}
            {minecraft.note || 'سرور هنوز تنظیم نشده است'}
          {/if}
        </p>
      </div>
      <a class="m-btn small ghost" href="/m/minecraft">جزئیات</a>
    </div>
  </section>
{/if}

<section class="m-card">
  <h2 class="m-title" style="font-size:16px">فید اجتماعی ریترو</h2>
  <p class="m-empty">بخش فید و اطلاعیه ها به زودی اضافه می شود.</p>
</section>
