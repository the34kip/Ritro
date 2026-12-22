<script lang="ts">
  /**
   * Release 104: the list of listings as the shared ListRow grid, with up to two
   * weighted ad rows inline (AdTile, row variant). Used by the directory, the library
   * and the tag views; the old per-page list markup is gone.
   */
  import ListRow, { type RowItem } from '$lib/components/ListRow.svelte';
  import AdTile from '$lib/components/AdTile.svelte';
  import { pickInlineAds, randomPositions, type AdSlot } from '$lib/ads';

  let {
    id = '',
    title = '',
    subtitle = '',
    eyebrow = '',
    level = 2,
    items = [] as RowItem[],
    limit = 0,
    moreHref = '',
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    downloadHref = null as ((item: RowItem) => string) | null,
    onDownload = null as ((item: RowItem) => void) | null,
    empty = 'هنوز چیزی این بخش منتشر نشده',
    locale = 'fa',
    ads = [] as AdSlot[]
  } = $props();

  let shown = $derived(limit > 0 ? items.slice(0, limit) : items);
  let hasMore = $derived(Boolean(moreHref) && (limit > 0 ? items.length >= limit : true));

  let inlineAds = $state<{ ad: AdSlot; before: number }[]>([]);
  $effect(() => {
    if (typeof window === 'undefined') return;
    const count = shown.length;
    if (count < 3 || !ads?.length) { inlineAds = []; return; }
    const picked = pickInlineAds(ads, 2);
    const positions = randomPositions(count, picked.length);
    inlineAds = picked.slice(0, positions.length).map((ad, i) => ({ ad, before: positions[i] }));
  });

  let rows = $derived.by(() => {
    const out: ({ kind: 'item'; item: RowItem } | { kind: 'ad'; ad: AdSlot })[] = [];
    const adAt = new Map<number, AdSlot>();
    for (const entry of inlineAds) adAt.set(entry.before, entry.ad);
    shown.forEach((item, idx) => {
      if (idx > 0 && adAt.has(idx)) out.push({ kind: 'ad', ad: adAt.get(idx) as AdSlot });
      out.push({ kind: 'item', item });
    });
    return out;
  });
</script>

<div class="sl-root">
  {#if title}
    <header class="section-head">
      <div class="titles">
        {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
        <svelte:element this={`h${level}`} id={id ? `${id}-title` : undefined}>{title}</svelte:element>
        {#if subtitle}<p>{subtitle}</p>{/if}
      </div>
      {#if hasMore && moreHref}
        <a class="more" href={moreHref}>{locale === 'en' ? 'All' : 'همه'}</a>
      {/if}
    </header>
  {/if}

  {#if shown.length}
    <div class="list-grid" id={id || undefined} role="list">
      {#each rows as row, rowIndex (row.kind === 'ad' ? `ad-${rowIndex}` : (row.item.id ?? row.item.slug))}
        {#if row.kind === 'ad'}
          <AdTile ad={row.ad} variant="row" {locale} />
        {:else}
          <div role="listitem">
            <ListRow item={row.item}
                     saved={saved[row.item.slug ?? ''] ?? Boolean(row.item.in_library ?? row.item.favourite)}
                     {signedIn} {onToggle} {downloadHref} {onDownload} {locale} eager={rowIndex < 2} />
          </div>
        {/if}
      {/each}
    </div>
    {#if hasMore && moreHref}
      <a class="btn secondary sl-more" href={moreHref}>{locale === 'en' ? 'More' : 'بیشتر'}</a>
    {/if}
  {:else if empty}
    <div class="empty-state"><span>{empty}</span></div>
  {/if}
</div>

<style>
  .sl-more{margin-top:var(--s4)}
</style>
