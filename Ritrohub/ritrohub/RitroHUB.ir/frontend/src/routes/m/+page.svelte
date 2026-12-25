<script lang="ts">
  /**
   * /m — Ritro Mobile home, rebuilt 2026-12-26 after the Steam mobile store home:
   * a full-bleed featured hero, then clean horizontal shelves of 2:3 covers from the
   * site feed (popular, games, Persian localizations, our own). No quick-link list,
   * no chips, no download buttons — /m never offers game files.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { page } from '$app/state';

  type FeedItem = { id: number; title: string; kind?: string; kind_label?: string; cover?: string; steam_appid?: number; company?: { name?: string } | null; publisher?: string; file_size_label?: string; url?: string };
  type Row = { key: string; title: string; eyebrow?: string; more_href?: string; items: FeedItem[] };
  type LibGame = { id: number; title: string; cover?: string; slug?: string; steam_appid?: number; version?: string };

  const SHELF_KEYS = ['steam_popular', 'top_games', 'localizations', 'own'];
  const FALLBACK_ICON: Record<string, string> = { game: 'gamepad', localization: 'persian-maker', tool: 'tools', mod: 'puzzle' };

  let currentUser = $derived((page.data as any)?.currentUser ?? null);
  let hero = $state<FeedItem | null>(null);
  let shelves = $state<Row[]>([]);
  let library = $state<LibGame[]>([]);
  let loading = $state(true);
  let error = $state('');

  function fallbackIcon(kind?: string): string { return FALLBACK_ICON[String(kind || '')] || 'gamepad'; }
  function heroImage(item: FeedItem): string {
    const appid = Number(item?.steam_appid || 0);
    if (appid > 0) return `https://shared.steamstatic.com/store_item_assets/steam/apps/${appid}/header.jpg`;
    return item?.cover || '';
  }
  function heroFallback(event: Event): void {
    const img = event.currentTarget as HTMLImageElement;
    const fb = hero?.cover || '';
    if (fb && img.getAttribute('src') !== fb) img.src = fb;
  }
  function moreLink(row: Row): string {
    if (row.key === 'localizations') return '/m/search?kind=localization';
    if (row.key === 'tools') return '/m/search?kind=tool';
    if (row.key === 'own') return '/m/search';
    return '/m/search?kind=game';
  }
  function gameKey(g: LibGame): string {
    if (g.id && g.id > 0) return String(g.id);
    return String(g.slug || g.title || '');
  }

  async function load() {
    loading = true; error = '';
    try {
      const feed = await api<any>('/api/feed');
      const rows: Row[] = Array.isArray(feed?.rows) ? feed.rows : [];
      const picked: Row[] = [];
      for (const key of SHELF_KEYS) {
        const row = rows.find((r) => r && r.key === key);
        if (row && Array.isArray(row.items) && row.items.length) picked.push(row);
      }
      if (currentUser) {
        const fy = rows.find((r) => r && r.key === 'for_you_games');
        if (fy && Array.isArray(fy.items) && fy.items.length) picked.splice(1, 0, fy);
      }
      shelves = picked;
      const pool: FeedItem[] = [
        ...((feed?.top_picks ?? []) as FeedItem[]),
        ...((rows.find((r) => r.key === 'steam_popular')?.items ?? []) as FeedItem[]),
        ...((rows.find((r) => r.key === 'top_games')?.items ?? []) as FeedItem[])
      ];
      hero = pool.find((x) => x && x.id && (x.steam_appid || x.cover)) || pool[0] || null;
    } catch {
      error = 'ارتباط با سرور برقرار نشد.';
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    load();
    if (currentUser) {
      api<{ items: LibGame[] }>('/api/launcher/library')
        .then((lib) => { library = lib.items ?? []; })
        .catch(() => { library = []; });
    }
  });
</script>

{#if hero}
  <a class="m-hero-bleed" href={`/m/game/${hero.id}`}>
    {#if heroImage(hero)}<img src={heroImage(hero)} alt={hero.title} onerror={heroFallback} />{/if}
    <div class="m-hero-bleed-body">
      <span class="m-hero-kicker">{hero.kind_label || 'ویژه'}</span>
      <h1 class="m-hero-title">{hero.title}</h1>
      <span class="m-hero-meta">{hero.company?.name || hero.publisher || hero.file_size_label || ''}</span>
    </div>
  </a>
{:else if loading}
  <div class="m-hero-skeleton"></div>
{:else}
  <section class="m-header">
    <h1 class="m-h1">ریترو موبایل</h1>
  </section>
{/if}

{#if currentUser && library.length}
  <section class="m-section">
    <div class="m-section-head">
      <h2 class="m-section-title">کتابخانه تو</h2>
      <a class="m-section-more" href="/m/games">همه</a>
    </div>
    <div class="m-shelf">
      {#each library.slice(0, 12) as game, gi (gameKey(game) + ':' + gi)}
        <a class="m-tile" href={`/m/game/${encodeURIComponent(gameKey(game))}`}>
          <div class="m-tile-art">
            {#if game.cover}
              <img src={game.cover} alt={game.title} loading="lazy" decoding="async" />
            {:else}
              <img class="m-tile-fallback" src="/assets/icons/pixel/gamepad.png" width="38" height="38" alt="" />
            {/if}
          </div>
          <div class="m-tile-name">{game.title || 'بازی نصب‌شده'}</div>
        </a>
      {/each}
    </div>
  </section>
{/if}

{#if error}
  <div class="m-sec">
    <div class="m-card">
      <p class="m-sub">{error}</p>
      <button class="m-btn small" type="button" onclick={load}>دوباره تلاش کن</button>
    </div>
  </div>
{/if}

{#each shelves as row (row.key)}
  <section class="m-section">
    <div class="m-section-head">
      <h2 class="m-section-title">{row.title}</h2>
      <a class="m-section-more" href={moreLink(row)}>همه</a>
    </div>
    <div class="m-shelf">
      {#each row.items as item, ii (item.id + ':' + ii)}
        <a class="m-tile" href={`/m/game/${item.id}`}>
          <div class="m-tile-art">
            {#if item.cover}
              <img src={item.cover} alt={item.title} loading="lazy" decoding="async" />
            {:else}
              <img class="m-tile-fallback" src={`/assets/icons/pixel/${fallbackIcon(item.kind)}.png`} width="38" height="38" alt="" />
            {/if}
          </div>
          <div class="m-tile-name">{item.title}</div>
        </a>
      {/each}
    </div>
  </section>
{/each}

{#if loading && !shelves.length}
  <p class="m-muted" style="padding:18px 14px 0">در حال خواندن بازی‌ها...</p>
{/if}
