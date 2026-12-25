<script lang="ts">
  /**
   * /m/game/[id] — one game from the account library, laid out after the Steam mobile
   * store app page: full-bleed hero, title, meta rows, tags, description.
   * It is an account/library page only: no download button or file link (owner rule).
   */
  import { onMount } from 'svelte';
  import { api, safeMediaUrl } from '$lib/api';
  import { page } from '$app/state';

  type Game = {
    id: number; listing_id?: number; steam_appid?: number; slug?: string;
    title: string; kind?: string; kind_label?: string; version?: string;
    source?: string; cover?: string; summary?: string; tags?: string[];
    file_format?: string; file_size_label?: string;
    rating_avg?: number; rating_count?: number; last_update_at?: string | null;
    installed_at?: string; installed_source?: string;
  };

  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let paramId = $derived(String((page.params as any)?.id || ''));
  let game = $state<Game | null>(null);
  let loading = $state(true);
  let error = $state('');

  const SOURCE_FA: Record<string, string> = { launcher: 'نصب‌شده با لانچر ریترو', steam: 'از کتابخانه استیم', system: 'پیدا شده روی سیستم' };
  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  function heroCover(g: Game): string {
    const appid = Number(g.steam_appid || 0);
    if (appid > 0) return `https://shared.steamstatic.com/store_item_assets/steam/apps/${appid}/header.jpg`;
    return safeMediaUrl(g.cover);
  }
  function dateFa(value?: string | null): string {
    if (!value) return '';
    try { return new Date(value).toLocaleDateString('fa-IR', { year: 'numeric', month: 'long', day: 'numeric' }); } catch { return ''; }
  }
  function matches(g: Game, id: string): boolean {
    const raw = decodeURIComponent(id);
    if (String(g.id || '') === raw) return true;
    if (g.slug && g.slug === raw) return true;
    if (g.steam_appid && String(g.steam_appid) === raw) return true;
    return false;
  }

  onMount(async () => {
    if (!currentUser) { loading = false; return; }
    try {
      const payload = await api<{ items: Game[] }>('/api/launcher/library');
      const list = payload.items ?? [];
      game = list.find((g) => matches(g, paramId)) || null;
      if (!game) error = 'این بازی در کتابخانه حسابت پیدا نشد.';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'کتابخانه دریافت نشد';
    } finally {
      loading = false;
    }
  });
</script>

{#if !currentUser}
  <section class="m-header">
    <span class="m-eyebrow">کتابخانه</span>
    <h1 class="m-h1">صفحه بازی</h1>
  </section>
  <div class="m-login">
    <p class="m-sub">برای دیدن بازی‌های حسابت وارد شو.</p>
    <a class="m-btn" href="/auth">ورود به حساب</a>
  </div>
{:else if loading}
  <section class="m-header"><h1 class="m-h1">در حال خواندن...</h1></section>
  <p class="m-muted" style="padding:0 14px">کتابخانه حسابت خوانده می‌شود.</p>
{:else if !game}
  <section class="m-header">
    <span class="m-eyebrow">کتابخانه</span>
    <h1 class="m-h1">بازی پیدا نشد</h1>
    <p class="m-sub">{error || 'این آیتم در کتابخانه حسابت نیست.'}</p>
  </section>
  <div class="m-sec">
    <a class="m-btn ghost" href="/m/games">بازگشت به کتابخانه</a>
  </div>
{:else}
  <div class="m-game-hero">
    {#if heroCover(game)}
      <img src={heroCover(game)} alt={game.title} />
    {:else}
      <img class="px" src="/assets/icons/pixel/gamepad.png" width="64" height="64" alt="" />
    {/if}
  </div>
  <div class="m-game-body">
    <div>
      <span class="m-eyebrow">کتابخانهٔ من</span>
      <h1 class="m-h1">{game.title || 'بازی نصب‌شده'}</h1>
    </div>

    <dl class="m-kv">
      <dt>وضعیت</dt>
      <dd>روی کامپیوترت نصب یا ثبت شده</dd>
      {#if game.source || game.installed_source}
        <dt>منبع</dt>
        <dd>{SOURCE_FA[String(game.source || game.installed_source)] || game.source || 'لانچر'}</dd>
      {/if}
      {#if game.kind || game.kind_label}
        <dt>نوع</dt>
        <dd>{game.kind_label || game.kind}</dd>
      {/if}
      {#if game.version}
        <dt>نسخه</dt>
        <dd><bdi dir="ltr">{game.version}</bdi></dd>
      {/if}
      {#if game.file_size_label}
        <dt>حجم</dt>
        <dd><bdi dir="ltr">{game.file_size_label}</bdi></dd>
      {/if}
      {#if game.file_format}
        <dt>فرمت</dt>
        <dd><bdi dir="ltr">{game.file_format}</bdi></dd>
      {/if}
      {#if game.steam_appid}
        <dt>شناسه استیم</dt>
        <dd><bdi dir="ltr">{game.steam_appid}</bdi></dd>
      {/if}
      {#if Number(game.rating_count || 0) > 0}
        <dt>امتیاز</dt>
        <dd><bdi dir="ltr">{Number(game.rating_avg || 0).toLocaleString('fa-IR', { maximumFractionDigits: 1 })}</bdi> از ۵ ({fa(Number(game.rating_count || 0))} رای)</dd>
      {/if}
      {#if dateFa(game.last_update_at)}
        <dt>آخرین تغییر</dt>
        <dd>{dateFa(game.last_update_at)}</dd>
      {/if}
      {#if dateFa(game.installed_at)}
        <dt>ثبت در حساب</dt>
        <dd>{dateFa(game.installed_at)}</dd>
      {/if}
    </dl>

    {#if game.summary}
      <p class="m-sub">{game.summary}</p>
    {/if}

    {#if game.tags?.length}
      <div>
        <div class="m-meta" style="margin-bottom:6px">برچسب‌ها</div>
        <div class="m-tag-row">
          {#each game.tags as tag (tag)}
            <span class="m-tag">{tag}</span>
          {/each}
        </div>
      </div>
    {/if}

    <div class="m-card" style="margin:0">
      <p class="m-sub">این صفحه فقط بازی‌های ثبت‌شده در حسابت را نشان می‌دهد. نسخه موبایل فایل بازی دانلود نمی‌کند؛ نصب و اجرا روی کامپیوتر با لانچر ریترو است.</p>
    </div>

    <div class="m-actions">
      <a class="m-btn ghost" style="flex:1" href="/m/games">کتابخانه</a>
      <a class="m-btn" style="flex:1" href="/download">لانچر ویندوز</a>
    </div>
  </div>
{/if}
