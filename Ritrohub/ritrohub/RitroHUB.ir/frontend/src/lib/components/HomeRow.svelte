<script lang="ts">
  /**
   * Release 104: one discovery row of portrait tiles on the shared PortraitTile, with one
   * weighted ad tile inline (AdTile). No frame, no radius, no fixed sizes; the row scrolls
   * sideways on every width and every listing appears once on the page (the parent dedupes).
   */
  import PortraitTile from '$lib/components/PortraitTile.svelte';
  import AdTile from '$lib/components/AdTile.svelte';
  import type { FeedCard } from '$lib/api';
  import { pickInlineAds, randomPositions, type AdSlot } from '$lib/ads';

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
    empty = '',
    ads = [] as AdSlot[]
  } = $props();

  let shown = $derived((limit > 0 ? items.slice(0, limit) : items).slice(0, 12));
  let inlineAd = $state<{ ad: AdSlot; index: number } | null>(null);

  $effect(() => {
    if (typeof window === 'undefined') return;
    const count = shown.length;
    if (count < 3 || !ads?.length) { inlineAd = null; return; }
    const picked = pickInlineAds(ads, 1);
    if (!picked.length) { inlineAd = null; return; }
    const pos = randomPositions(count, 1)[0] ?? 1;
    inlineAd = { ad: picked[0], index: pos };
  });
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
        {#if inlineAd && inlineAd.index === index}
          <AdTile ad={inlineAd.ad} variant="portrait" {locale} />
        {/if}
        <PortraitTile {card} {index} {saved} {signedIn} {onToggle} {locale} />
      {/each}
    </div>
  {:else}
    <p class="muted">{empty || (locale === 'en' ? 'Nothing here yet.' : 'هنوز چیزی این بخش نیست')}</p>
  {/if}
</section>
