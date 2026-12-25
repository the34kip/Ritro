<script lang="ts">
  /**
   * Release 104: «بازی های برتر» — up to 8 top picks in the shared PortraitTile grid:
   * four across on desktop, two across on a phone. The section header is the site's
   * one section pattern (eyebrow + h2 + a «همه» link).
   */
  import PortraitTile from '$lib/components/PortraitTile.svelte';
  import type { FeedCard } from '$lib/api';

  let {
    id = 'top-picks',
    eyebrow = '',
    title = '',
    items = [] as (FeedCard & { rank?: number })[],
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    moreHref = '',
    moreLabel = '',
    locale = 'fa'
  } = $props();

  let shown = $derived((items ?? []).slice(0, 8));
</script>

<section class="top-picks" id={id} aria-labelledby={`${id}-title`}>
  <header class="section-head">
    <div class="titles">
      {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
      <h2 id={`${id}-title`}>{title}</h2>
    </div>
    {#if moreHref}
      <a class="more" href={moreHref}>{moreLabel || (locale === 'en' ? 'View all' : 'همه')}</a>
    {/if}
  </header>

  {#if shown.length}
    <div class="tile-grid">
      {#each shown as card, index (card.id ?? card.slug)}
        <PortraitTile {card} rank={card.rank ?? index + 1} {index} {saved} {signedIn} {onToggle} {locale} />
      {/each}
    </div>
  {/if}
</section>
