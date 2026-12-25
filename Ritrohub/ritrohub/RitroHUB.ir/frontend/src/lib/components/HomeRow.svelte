<script lang="ts">
  /**
   * Release 104: one discovery row of portrait tiles on the shared PortraitTile, with one
   * weighted ad tile inline (AdTile). No frame, no radius, no fixed sizes; the row scrolls
   * sideways on every width and every listing appears once on the page (the parent dedupes).
   */
  import PortraitTile from '$lib/components/PortraitTile.svelte';
  import type { FeedCard } from '$lib/api';

  let {
    id = 'row',
    eyebrow = '',
    title = '',
    subtitle = '',
    items = [] as FeedCard[],
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    moreHref = '',
    moreLabel = '',
    locale = 'fa',
    limit = 0,
    empty = ''
  } = $props();

  let shown = $derived((limit > 0 ? items.slice(0, limit) : items).slice(0, 12));
</script>

<section class="home-row" id={id} aria-labelledby={`${id}-title`}>
  <header class="section-head">
    <div class="titles">
      {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
      <h2 id={`${id}-title`}>{title}</h2>
      {#if subtitle}<p>{subtitle}</p>{/if}
    </div>
    {#if moreHref}
      <a class="more" href={moreHref}>{moreLabel || (locale === 'en' ? 'View all' : 'همه')}</a>
    {/if}
  </header>

  {#if shown.length}
    <div class="tile-track">
      {#each shown as card, index (card.id ?? card.slug)}
        <PortraitTile {card} {index} {saved} {signedIn} {onToggle} {locale} />
      {/each}
    </div>
  {:else}
    <p class="muted">{empty || (locale === 'en' ? 'Nothing here yet.' : 'هنوز چیزی در این بخش نیست')}</p>
  {/if}
</section>
