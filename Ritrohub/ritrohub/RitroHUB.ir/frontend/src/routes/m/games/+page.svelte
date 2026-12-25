<script lang="ts">
  /**
   * /m/games — the account's registered games (GET /api/launcher/library). These are the
   * games the launcher synced from the PC; the phone only lists/opens them and never
   * offers a download.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type Game = { id: number; title: string; version?: string; source?: string; kind?: string; steam_appid?: number; installed_at?: string };
  let items = $state<Game[]>([]);
  let total = $state(0);
  let loading = $state(true);
  let error = $state('');
  let currentUser = $derived((page.data as any)?.currentUser ?? null);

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

  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');
</script>

<h1 class="m-title">کتابخانه بازی ها</h1>
<p class="m-sub">بازی هایی که با لانچر روی کامپیوترت نصب یا پیدا شده و به حسابت ثبت شده اند. نسخه موبایل بازی دانلود نمی کند؛ هر بازی را روی گوشی خودت نصب می کنی.</p>

{#if !currentUser}
  <div class="m-login">
    <p class="m-sub">برای دیدن کتابخانه ات وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else if error}
  <p class="m-error" role="alert">{error}</p>
  <button class="m-btn ghost" onclick={load}>دوباره تلاش کن</button>
{:else if loading}
  <p class="m-muted">در حال خواندن کتابخانه...</p>
{:else if !items.length}
  <div class="m-card">
    <p class="m-empty">هنوز بازی ای روی حسابت ثبت نشده. لانچر را روی کامپیوتر باز کن تا بازی هایت اینجا ظاهر شوند.</p>
    <a class="m-btn ghost" href="/download">دانلود لانچر ویندوز</a>
  </div>
{:else}
  <p class="m-muted">{fa(total)} بازی در حساب</p>
  <div class="m-list">
    {#each items as game (game.id)}
      <div class="m-game">
        <div class="m-game-cover">
          <img class="px" src="/assets/icons/pixel/gamepad.png" width="28" height="28" alt="" />
        </div>
        <div>
          <div class="m-name">{game.title || 'بازی نصب شده'}</div>
          <div class="m-meta">
            {game.kind === 'game' ? 'بازی' : (game.kind || 'بازی')}
            {game.version ? ` — نسخه ${game.version}` : ''}
            {game.source === 'launcher' ? ' — ثبت شده با لانچر' : ''}
          </div>
        </div>
      </div>
    {/each}
  </div>
  <button class="m-btn ghost" onclick={load}>به روزرسانی</button>
{/if}
