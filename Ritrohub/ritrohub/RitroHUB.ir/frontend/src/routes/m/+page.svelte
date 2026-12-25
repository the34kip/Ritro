<script lang="ts">
  /**
   * /m — Ritro Mobile home. Reads the mobile bootstrap document and the Minecraft status.
   * No download listings, feeds or files are fetched or shown here.
   * Owner 2026-12-25 (Steam UI pass): a Steam-like hero at the top, the sections as clean
   * square rows, and the developer "app status" card is gone.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Section = { key: string; title: string; description: string; endpoints?: string[] };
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
      minecraft = await api<any>('/api/mobile/minecraft').catch(() => null);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اتصال به سرور برقرار نشد';
    } finally {
      loading = false;
    }
  });
</script>

<section class="m-hero">
  <span class="m-hero-eyebrow">RITRO MOBILE</span>
  {#if currentUser}
    <h1 class="m-title">سلام {displayName || 'رفیق'}</h1>
    <p class="m-sub">کتابخانه، دوستان و چت، LAN مجازی و فروشگاه RP همه روی حسابت. بازی ها را روی گوشی خودت نصب می کنی.</p>
    <div class="m-actions">
      <a class="m-btn" href="/m/games">کتابخانه بازی ها</a>
      <a class="m-btn ghost" href="/m/friends">دوستان و چت</a>
    </div>
  {:else}
    <h1 class="m-title">ریترو موبایل</h1>
    <p class="m-sub">دوست ها، چت و صدای گروهی، LAN مجازی، فروشگاه RP و کتابخانه حسابت همه یک جا. برای دیدن حسابت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود با GitHub یا Steam</a>
  {/if}
</section>

{#if error}<p class="m-error" role="alert">{error}</p>{/if}
{#if loading}<p class="m-muted">در حال خواندن وضعیت...</p>{/if}

<div class="m-section-head">
  <h2 class="m-section-title">بخش ها</h2>
  <span class="m-muted">همه بخش های حسابت</span>
</div>
<div class="m-grid">
  {#each TILES as tile (tile.key)}
    <a class="m-tile" href={tile.href}>
      <img src={`/assets/icons/pixel/${tile.icon}.png`} width="28" height="28" alt="" />
      <span>
        <strong>{tile.title}</strong><br />
        <small>{tile.desc}</small>
      </span>
    </a>
  {/each}
</div>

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

<style>
  :global(.m-shell){font-family:'Ritro Estedad',Estedad,system-ui,-apple-system,'Segoe UI',sans-serif}
  :global(.m-tab){border-top:3px solid transparent}
  :global(.m-tab.active){border-top-color:var(--m-accent)}
  :global(.m-tab img){filter:grayscale(1) brightness(1.5)}
  :global(.m-tab.active img){filter:none}
  .m-hero{background:var(--m-surface);padding:20px 16px;display:grid;gap:10px;border-inline-start:3px solid var(--m-accent)}
  .m-hero-eyebrow{font-size:10.5px;letter-spacing:.16em;color:var(--m-accent);font-weight:700}
  .m-hero .m-title{font-size:26px;line-height:1.25}
  .m-hero .m-btn{width:auto;flex:1 1 auto}
  .m-section-head{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin-top:4px}
  .m-section-head .m-section-title{margin:0}
  .m-tile{border-top:2px solid var(--m-surface-2);transition:background-color .15s ease}
  .m-tile:active{background:var(--m-surface-2)}
  .m-tile strong{font-weight:700}
</style>
