<script lang="ts">
  /**
   * Release 104: the list of listings as the shared ListRow grid. Used by the directory,
   * the library and the tag views; the old per-page list markup is gone.
   */
  import ListRow, { type RowItem } from '$lib/components/ListRow.svelte';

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
    empty = 'هنوز چیزی در این بخش منتشر نشده',
    locale = 'fa'
  } = $props();

  let shown = $derived(limit > 0 ? items.slice(0, limit) : items);
  let hasMore = $derived(Boolean(moreHref) && (limit > 0 ? items.length >= limit : true));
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
      {#each shown as item, rowIndex (item.id ?? item.slug)}
        <div role="listitem">
          <ListRow {item}
                   saved={saved[item.slug ?? ''] ?? Boolean(item.in_library ?? item.favourite)}
                   {signedIn} {onToggle} {downloadHref} {onDownload} {locale} eager={rowIndex < 2} />
        </div>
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
