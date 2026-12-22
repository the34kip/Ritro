<script lang="ts">
  /**
   * Glass Dusk hub for the homepage and the downloads page:
   *  - a header band (full on home, compact on downloads) with stats from feed counts,
   *    a «continue» card from the visitor's recent views and a two-week bar built from
   *    the real published dates of the items it is given;
   *  - a cover wall (2:3 tiles) with a kind filter and a live title search.
   */
  import { onMount } from 'svelte';
  import { getRecentViews, type RecentView } from '$lib/recent';
  import { cardArt } from '$lib/cardArt';

  type Item = {
    slug?: string;
    title?: string;
    cover?: string;
    kind?: string;
    kind_label?: string;
    rating_avg?: number;
    tags?: string[];
    published_at?: string | null;
    last_update_at?: string | null;
    href?: string;
    [key: string]: any;
  };
  type Stat = { label: string; value: number };
  type KindRow = { kind: string; label: string; count: number };

  let {
    locale = 'fa',
    mode = 'full',
    eyebrow = 'RITROHUB',
    title = '',
    lead = '',
    stats = [] as Stat[],
    items = [] as Item[],
    kinds = [] as KindRow[],
    wallEyebrow = 'RITRO / WALL',
    wallTitle = ''
  }: {
    locale?: 'fa' | 'en';
    mode?: 'full' | 'compact';
    eyebrow?: string;
    title?: string;
    lead?: string;
    stats?: Stat[];
    items?: Item[];
    kinds?: KindRow[];
    wallEyebrow?: string;
    wallTitle?: string;
  } = $props();

  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  const initial = (value: unknown) => String(value ?? '?').trim().charAt(0).toUpperCase();

  // Continue card: the last listing this visitor opened, from their own browser.
  let recent = $state<RecentView[]>([]);
  onMount(() => {
    recent = getRecentViews();
  });
  let cont = $derived(recent[0] ?? null);

  // Two-week bar: real published dates of the items this page already has.
  let weekBars = $derived.by(() => {
    const days = 14;
    const counts = new Array<number>(days).fill(0);
    const dayMs = 86400000;
    const now = Date.now();
    for (const item of items ?? []) {
      const raw = item?.published_at ?? item?.last_update_at ?? null;
      const t = raw ? Date.parse(String(raw)) : NaN;
      if (!Number.isFinite(t)) continue;
      const diff = Math.floor((now - t) / dayMs);
      if (diff >= 0 && diff < days) counts[days - 1 - diff] += 1;
    }
    const max = Math.max(1, ...counts);
    return counts.map((count) => ({ count, pct: Math.max(6, Math.round((count / max) * 100)) }));
  });
  let weekTotal = $derived(weekBars.reduce((sum, bar) => sum + bar.count, 0));

  // Cover wall: kind chips and live search.
  let wallKind = $state('all');
  let wallQuery = $state('');

  let chipKinds = $derived.by<KindRow[]>(() => {
    const given = (kinds ?? []).filter((row: any) => row && row.kind && Number(row.count || 0) > 0);
    if (given.length) {
      return given.map((row: any) => ({
        kind: String(row.kind),
        label: String(row.label ?? row.kind),
        count: Number(row.count || 0)
      }));
    }
    const map = new Map<string, KindRow>();
    for (const item of items ?? []) {
      const kind = String(item?.kind ?? '');
      if (!kind) continue;
      const cur = map.get(kind);
      if (cur) cur.count += 1;
      else map.set(kind, { kind, label: String(item?.kind_label ?? kind), count: 1 });
    }
    return [...map.values()];
  });

  let filtered = $derived.by(() => {
    const query = wallQuery.trim().toLowerCase();
    return (items ?? [])
      .filter((item) => item && (item.slug || item.href))
      .filter((item) => {
        if (wallKind === 'all') return true;
        const kind = String(item.kind ?? '');
        if (wallKind === 'game') return kind === 'game' || kind === 'featured';
        return kind === wallKind;
      })
      .filter((item) => {
        if (!query) return true;
        const haystack = [
          String(item.title ?? ''),
          String(item.kind_label ?? ''),
          String(item.kind ?? ''),
          Array.isArray(item.tags) ? item.tags.join(' ') : ''
        ]
          .join(' ')
          .toLowerCase();
        return haystack.includes(query);
      })
      .slice(0, 48);
  });

  function ratingOf(item: Item): string {
    const value = Number(item?.rating_avg || 0);
    if (!(value > 0)) return '';
    return value.toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR', { maximumFractionDigits: 1 });
  }
</script>

{#if mode === 'full'}
  <section class="gd-homehead" aria-labelledby="gd-home-title">
    <div class="gd-hero-copy">
      <div class="gd-eyebrow"><span class="gd-eyebrow-line"></span>{eyebrow}</div>
      <h1 class="gd-hero-title" id="gd-home-title"><bdi dir="auto">{title}</bdi></h1>
      {#if lead}<p class="gd-hero-lead">{lead}</p>{/if}
      <div class="gd-hero-actions">
        <a class="gd-btn gd-btn-accent" href="/downloads">{locale === 'en' ? 'Browse all downloads' : 'دیدن همهٔ دانلود‌ها'}</a>
        <a class="gd-btn gd-btn-line" href="/downloads?kind=localization">{locale === 'en' ? 'Persian localizations' : 'فارسی‌سازها'}</a>
      </div>
      {#if stats.length}
        <ul class="gd-hero-stats">
          {#each stats as stat (stat.label)}
            <li><b>{fa(stat.value)}</b><span>{stat.label}</span></li>
          {/each}
        </ul>
      {/if}
    </div>
    <div class="gd-hero-media">
      {#if cont}
        <a class="gd-continue" href={cont.url}>
          <span class="gd-continue-cover">
            {#if cont.cover}
              <img src={cont.cover} alt="" loading="lazy" decoding="async" />
            {:else}
              <span class="gd-cc-blank" aria-hidden="true">{initial(cont.title)}</span>
            {/if}
            <span class="gd-cc-tint"></span>
          </span>
          <span class="gd-continue-body">
            <span class="gd-continue-label">{locale === 'en' ? 'Continue where you left off' : 'ادامه از جایی که رفتی'}</span>
            <b dir="auto">{cont.title}</b>
            <span class="gd-continue-meta">{cont.kind_label || cont.kind}</span>
          </span>
        </a>
      {/if}
      <div class="gd-week">
        <div class="gd-week-head">
          <span>{locale === 'en' ? 'Published in the last 14 days' : 'منتشرشده در ۱۴ روز اخیر'}</span>
          <b>{fa(weekTotal)}</b>
        </div>
        <div class="gd-week-bars" aria-hidden="true">
          {#each weekBars as bar, index (index)}
            <span style={`height:${bar.pct}%`}></span>
          {/each}
        </div>
      </div>
    </div>
  </section>
{:else}
  <section class="gd-dlhead" aria-label={locale === 'en' ? 'At a glance' : 'یه نگاه'}>
    {#if cont}
      <a class="gd-continue" href={cont.url}>
        <span class="gd-continue-cover">
          {#if cont.cover}
            <img src={cont.cover} alt="" loading="lazy" decoding="async" />
          {:else}
            <span class="gd-cc-blank" aria-hidden="true">{initial(cont.title)}</span>
          {/if}
          <span class="gd-cc-tint"></span>
        </span>
        <span class="gd-continue-body">
          <span class="gd-continue-label">{locale === 'en' ? 'Continue where you left off' : 'ادامه از جایی که رفتی'}</span>
          <b dir="auto">{cont.title}</b>
          <span class="gd-continue-meta">{cont.kind_label || cont.kind}</span>
        </span>
      </a>
    {/if}
    <div class="gd-week">
      <div class="gd-week-head">
        <span>{locale === 'en' ? 'Published in the last 14 days' : 'منتشرشده در ۱۴ روز اخیر'}</span>
        <b>{fa(weekTotal)}</b>
      </div>
      <div class="gd-week-bars" aria-hidden="true">
        {#each weekBars as bar, index (index)}
          <span style={`height:${bar.pct}%`}></span>
        {/each}
      </div>
    </div>
    {#if stats.length}
      <ul class="gd-hero-stats gd-dl-stats">
        {#each stats as stat (stat.label)}
          <li><b>{fa(stat.value)}</b><span>{stat.label}</span></li>
        {/each}
      </ul>
    {/if}
  </section>
{/if}

<section class="gd-wall-block" id="cover-wall" aria-label={wallTitle || (locale === 'en' ? 'Cover wall' : 'دیوار کاورها')}>
  <header class="gd-wall-head">
    <div>
      <span class="eyebrow">{wallEyebrow}</span>
      <h2>{wallTitle || (locale === 'en' ? 'Cover wall' : 'دیوار کاورها')}</h2>
    </div>
    <form class="gd-wall-search" role="search" method="GET" action="/downloads">
      <input
        type="search"
        name="q"
        bind:value={wallQuery}
        maxlength="80"
        autocomplete="off"
        placeholder={locale === 'en' ? 'Filter covers by title…' : 'فیلتر کاورها با عنوان…'}
        aria-label={locale === 'en' ? 'Search covers' : 'جست‌وجو در کاورها'}
      />
    </form>
  </header>

  {#if chipKinds.length}
    <div class="gd-wall-chips" role="group" aria-label={locale === 'en' ? 'Kind' : 'نوع'}>
      <button type="button" class="gd-chip" class:is-active={wallKind === 'all'} onclick={() => (wallKind = 'all')}>
        {locale === 'en' ? 'All' : 'همه'}
      </button>
      {#each chipKinds as row (row.kind)}
        <button type="button" class="gd-chip" class:is-active={wallKind === row.kind} onclick={() => (wallKind = row.kind)}>
          <bdi dir="auto">{row.label}</bdi><small>{fa(row.count)}</small>
        </button>
      {/each}
    </div>
  {/if}

  {#if filtered.length}
    <div class="gd-cover-grid">
      {#each filtered as item, index (item.slug || item.href || index)}
        {@const art = cardArt(item, locale)}
        <article class="gd-cover-card">
          <a class="gd-cc-media" href={item.href || `/downloads/${item.slug}`} aria-label={item.title || ''}>
            {#if art.image}
              <img class:darkened={art.overlay} src={art.image} alt="" loading="lazy" decoding="async" />
            {:else}
              <span class="gd-cc-blank" aria-hidden="true">{initial(item.title)}</span>
            {/if}
            {#if art.overlay}<span class="gd-hub-label" dir="auto">{art.label}</span>{/if}
            <span class="gd-cc-tint"></span>
          </a>
          <h3><bdi dir="auto">{item.title || ''}</bdi></h3>
          <div class="gd-cc-meta">
            <span class="gd-tint"></span>
            <span>{item.kind_label || item.kind || ''}</span>
            {#if ratingOf(item)}<i>·</i><span>{ratingOf(item)}</span>{/if}
          </div>
        </article>
      {/each}
    </div>
  {:else}
    <p class="muted gd-wall-empty">{locale === 'en' ? 'Nothing matches that filter.' : 'چیزی با این فیلتر پیدا نشد.'}</p>
  {/if}
</section>

<style>
  .gd-cc-media img.darkened{filter:brightness(.5)}
  .gd-hub-label{position:absolute;inset:0;z-index:1;display:grid;place-items:center;padding:10%;pointer-events:none;background:linear-gradient(180deg,rgba(0,0,0,.25),rgba(0,0,0,.45));color:#fff;font-family:'Ritro Sorena',var(--face-display);font-weight:800;font-size:clamp(17px,1.5vw,26px);line-height:1.2;letter-spacing:0;text-align:center;text-shadow:0 1px 2px rgba(0,0,0,.6)}
  @media (max-width:700px){.gd-hub-label{font-size:clamp(15px,4.2vw,22px)}}
</style>
