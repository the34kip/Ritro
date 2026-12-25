<script lang="ts">
  /**
   * /m/search — the store search behind the header search button: one field (Steam mobile
   * store style), a result count line, then a clean 2-column grid of big 2:3 covers.
   * Supports ?q= and ?kind= (game, localization, tool, mod).
   */
  import { onMount } from 'svelte';
  import { page } from '$app/state';
  import { api } from '$lib/api';

  type Item = { id: number; title: string; cover?: string; kind?: string; kind_label?: string };

  const FALLBACK_ICON: Record<string, string> = { game: 'gamepad', localization: 'persian-maker', tool: 'tools', mod: 'puzzle' };
  const TITLES: Record<string, string> = { localization: 'فارسی سازها', tool: 'ابزارها', mod: 'مودها', game: 'بازی ها' };

  let q = $derived(String(page.url.searchParams.get('q') || '').trim());
  let kind = $derived(String(page.url.searchParams.get('kind') || '').trim());
  let items = $state<Item[]>([]);
  let total = $state(0);
  let loading = $state(true);
  let error = $state('');
  let lastKey = '';
  let heading = $derived(q ? 'جستجو' : (TITLES[kind] || 'همه بازی ها'));

  const fa = (n: number) => Number(n || 0).toLocaleString('fa-IR');

  async function load(searchQ: string, searchKind: string) {
    loading = true; error = '';
    try {
      const params = new URLSearchParams({ limit: '48', sort: 'popular' });
      if (searchQ) params.set('q', searchQ);
      if (searchKind) params.set('kind', searchKind);
      const res = await api<any>('/api/downloads?' + params.toString());
      items = res.items ?? [];
      total = Number(res.total ?? items.length);
    } catch {
      error = 'نتایج جستجو خوانده نشد.';
      items = []; total = 0;
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    const k = q + '|' + kind;
    if (k === lastKey) return;
    lastKey = k;
    load(q, kind);
  });
</script>

<section class="m-header">
  <h1 class="m-h1">{heading}</h1>
  <form class="m-searchbar" action="/m/search" method="get">
    <input type="search" name="q" value={q} placeholder="جستجوی بازی، مود یا فارسی ساز" aria-label="جستجو" autocomplete="off" />
    {#if kind}<input type="hidden" name="kind" value={kind} />{/if}
    <button type="submit" aria-label="جستجو">
      <img src="/assets/icons/pixel/search.png" width="20" height="20" alt="" />
    </button>
  </form>
</section>

{#if loading}
  <p class="m-muted" style="padding:16px 14px 0">در حال جستجو...</p>
{:else if error}
  <p class="m-error" style="padding:14px 14px 0" role="alert">{error}</p>
{:else}
  <p class="m-count">{fa(total)} نتیجه</p>
  {#if items.length}
    <div class="m-grid">
      {#each items as item, ii (item.id + ':' + ii)}
        <a class="m-tile" href={`/m/game/${item.id}`}>
          <div class="m-tile-art">
            {#if item.cover}
              <img src={item.cover} alt={item.title} loading="lazy" decoding="async" />
            {:else}
              <img class="m-tile-fallback" src={`/assets/icons/pixel/${FALLBACK_ICON[String(item.kind || '')] || 'gamepad'}.png`} width="38" height="38" alt="" />
            {/if}
          </div>
          <div class="m-tile-name">{item.title}</div>
        </a>
      {/each}
    </div>
  {:else}
    <p class="m-empty">چیزی با این جستجو پیدا نشد.</p>
  {/if}
{/if}
