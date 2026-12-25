<script lang="ts">
  /**
   * /m/games — the account's registered games (GET /api/launcher/library), laid out like
   * the Steam mobile library: a slim search field and a 2-column grid of large 2:3 covers.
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
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  function gameKey(g: Game): string {
    if (g.id && g.id > 0) return String(g.id);
    return String(g.slug || g.title || '');
  }

  let filtered = $derived(items.filter((g) => {
    const q = query.trim().toLowerCase();
    return !q || String(g.title || '').toLowerCase().includes(q);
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
  <h1 class="m-h1">کتابخانه من</h1>
  <p class="m-sub">بازی هایی که با لانچر روی کامپیوترت نصب یا ثبت شده اند. نسخه موبایل بازی دانلود نمی کند؛ هر بازی را روی گوشی خودت نصب می کنی.</p>
</section>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن کتابخانه ات وارد شو.</p>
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
      <p class="m-empty">هنوز بازی ای روی حسابت ثبت نشده. لانچر را روی کامپیوتر باز کن تا بازی هایت اینجا ظاهر شوند.</p>
    </div>
    <a class="m-btn ghost" href="/download">دانلود لانچر ویندوز</a>
  </div>
{:else}
  <div class="m-sec">
    <input class="m-input" type="search" bind:value={query} placeholder="جستجو در کتابخانه" aria-label="جستجو در کتابخانه" autocomplete="off" />
  </div>
  <div class="m-row" style="padding:12px 14px 0">
    <span class="m-count" style="padding:0">{fa(filtered.length)} از {fa(total)} بازی</span>
    <button class="m-link-more" type="button" onclick={load}>به روزرسانی</button>
  </div>

  {#if !filtered.length}
    <p class="m-empty">بازی ای با این اسم پیدا نشد.</p>
  {:else}
    <div class="m-grid">
      {#each filtered as game, gi (gameKey(game) + ':' + gi)}
        <a class="m-tile" href={`/m/game/${encodeURIComponent(gameKey(game))}`}>
          <div class="m-tile-art">
            {#if game.cover}
              <img src={game.cover} alt={game.title} loading="lazy" decoding="async" />
            {:else}
              <img class="m-tile-fallback" src="/assets/icons/pixel/gamepad.png" width="38" height="38" alt="" />
            {/if}
          </div>
          <div class="m-tile-name">{game.title || 'بازی نصب شده'}</div>
        </a>
      {/each}
    </div>
  {/if}
{/if}
