<script lang="ts">
  /**
   * (c) Steam "Deals For You"-shaped grid: a heading with a «مشاهده همه» button over 16:9
   * tiles, four across on desktop (three, two, one as the screen narrows). No prices or
   * discount badges: games are free downloads, so each tile shows its size (حجم) and
   * download count instead.
   */
  import StoreWideTile from '$lib/components/StoreWideTile.svelte';
  import type { FeedCard } from '$lib/api';

  let {
    title = '',
    eyebrow = '',
    items = [] as FeedCard[],
    moreHref = '',
    moreLabel = '',
    locale = 'fa',
    limit = 8
  }: {
    title?: string;
    eyebrow?: string;
    items?: FeedCard[];
    moreHref?: string;
    moreLabel?: string;
    locale?: 'fa' | 'en';
    limit?: number;
  } = $props();

  let list = $derived((Array.isArray(items) ? items : []).slice(0, limit));
</script>

{#if list.length}
  <section class="swgrid" aria-labelledby="swgrid-title">
    <header class="swgrid-head">
      <div class="swgrid-titles">
        {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
        <h2 id="swgrid-title">{title}</h2>
      </div>
      {#if moreHref}
        <a class="sbox-more" href={moreHref}>{moreLabel || (locale === 'en' ? 'See more' : 'مشاهده همه')}</a>
      {/if}
    </header>
    <div class="swgrid-grid">
      {#each list as card, index (card.slug ?? card.id ?? index)}
        <StoreWideTile {card} {locale} {index} />
      {/each}
    </div>
  </section>
{/if}
