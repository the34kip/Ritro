<script lang="ts">
  /**
   * /m/games — the account's registered games (GET /api/launcher/library), laid out like
   * the Steam mobile library: search field, filter chips, 3-column 2:3 cover grid.
   * The phone only lists/opens them and never offers a download.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Game = { id: number; title: string; version?: string; source?: string; kind?: string; steam_appid?: number; slug?: string; cover?: string; installed_at?: string };
  let items = $state<Game[]>([]);
  let total = $state(0);
  let loading = $state(true);
  let error = $state('');
  let query = $state('');
  let filter = $state('all');
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

  const SOURCE_FA: Record<string, string> = { launcher: 'لانچر', steam: 'استیم', system: 'سیستم' };
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  function gameKey(g: Game): string {
    if (g.id && g.id > 0) return String(g.id);
    return String(g.slug || g.title || '');
  }

  let sources = $derived(Array.from(new Set(items.map((g) => String(g.source || 'launcher')))));
  let filtered = $derived(items.filter((g) => {
    const q = query.trim().toLowerCase();
    if (q && !String(g.title || '').toLowerCase().includes(q)) return false;
    if (filter !== 'all' && String(g.source || 'launcher') !== filter) return false;
    return true;
  }));

  async function load() {
    if (!currentUser) { loading = false; return; }
    error = '';
    loading = true;
    try {
      const payload = await api<{ items: Game[]; total: number }>('/api/launcher/library');
      items = payload.items ?? [];
      total = Number(payload.total ?? items.length);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'کتابخانه دریافت نشد';
    } finally {
      loading = false;
    }
  }
  onMount(load);
</script>

<section class="m-header">
  <span class="m-eyebrow">کتابخانه</span>
  <h1 class="m-h1">کتابخانهٔ من</h1>
  <p class="m-sub">بازی‌هایی که با لانچر روی کامپیوترت نصب یا پیدا شده و به حسابت ثبت شده‌اند. نسخه موبایل بازی دانلود نمی‌کند؛ هر بازی را روی گوشی خودت نصب می‌کنی.</p>
</section>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن کتابخانه‌ات وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else if error}
  <div class="m-sec">
    <p class="m-error" role="alert">{error}</p>
    <button class="m-btn ghost" type="button" onclick={load}>دوباره تلاش کن</button>
  </div>
{:else if loading}
  <p class="m-muted" style="padding:16px 14px 0">در حال خواندن کتابخانه...</p>
{:else if !items.length}
  <div class="m-sec">
    <div class="m-card">
      <p class="m-empty">هنوز بازی‌ای روی حسابت ثبت نشده. لانچر را روی کامپیوتر باز کن تا بازی‌هایت اینجا ظاهر شوند.</p>
    </div>
    <a class="m-btn ghost" href="/download">دانلود لانچر ویندوز</a>
  </div>
{:else}
  <div class="m-search">
    <img src="/assets/icons/pixel/search.png" width="18" height="18" alt="" />
    <input bind:value={query} placeholder="جست‌وجو در کتابخانه" aria-label="جست‌وجو در کتابخانه" autocomplete="off" />
  </div>
  {#if sources.length > 1}
    <div class="m-chip-row" aria-label="فیلتر منبع">
      <button class="m-chip" class:on={filter === 'all'} type="button" onclick={() => (filter = 'all')}>همه</button>
      {#each sources as src (src)}
        <button class="m-chip" class:on={filter === src} type="button" onclick={() => (filter = src)}>{SOURCE_FA[src] || src}</button>
      {/each}
    </div>
  {/if}

  <div class="m-row" style="padding:12px 14px 0">
    <span class="m-muted">{fa(filtered.length)} از {fa(total)} بازی</span>
    <button class="m-btn small ghost" type="button" onclick={load}>به‌روزرسانی</button>
  </div>

  {#if !filtered.length}
    <p class="m-empty">بازی‌ای با این جست‌وجو پیدا نشد.</p>
  {:else}
    <div class="m-grid-covers">
      {#each filtered as game (gameKey(game))}
        <a class="m-cover-card" href={`/m/game/${encodeURIComponent(gameKey(game))}`}>
          <div class="m-cover">
            {#if game.cover}
              <img src={game.cover} alt={game.title} loading="lazy" decoding="async" />
            {:else}
              <img class="px" src="/assets/icons/pixel/gamepad.png" width="34" height="34" alt="" />
            {/if}
          </div>
          <span class="m-cover-title">{game.title || 'بازی نصب‌شده'}</span>
          <span class="m-cover-sub">{SOURCE_FA[String(game.source || 'launcher')] || 'لانچر'}{game.version ? ` · ${game.version}` : ''}</span>
        </a>
      {/each}
    </div>
  {/if}
{/if}
