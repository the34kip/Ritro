<script lang="ts">
  /**
   * (g)/(i) Big 16:9 row: a heading with an optional chip (a month for the new releases,
   * a genre name for genre rows) and 2–3 big wide tiles (one per column, up to 3 on
   * desktop). Used for «تازه ترین ها» and the genre rows.
   */
  import StoreWideTile from '$lib/components/StoreWideTile.svelte';
  import type { FeedCard } from '$lib/api';

  let {
    id = 'sbigrow',
    title = '',
    eyebrow = '',
    chip = '',
    items = [] as FeedCard[],
    moreHref = '',
    moreLabel = '',
    locale = 'fa',
    limit = 3
  }: {
    id?: string;
    title?: string;
    eyebrow?: string;
    chip?: string;
    items?: FeedCard[];
    moreHref?: string;
    moreLabel?: string;
    locale?: 'fa' | 'en';
    limit?: number;
  } = $props();

  let list = $derived((Array.isArray(items) ? items : []).slice(0, Math.max(1, limit)));
</script>

{#if list.length}
  <section class="sbigrow" id={id} aria-labelledby={`${id}-title`}>
    <header class="sbigrow-head">
      <div class="sbigrow-titles">
        {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
        <h2 id={`${id}-title`}>{title}</h2>
        {#if chip}<span class="sbigrow-chip">{chip}</span>{/if}
      </div>
      {#if moreHref}
        <a class="sbox-more" href={moreHref}>{moreLabel || (locale === 'en' ? 'See more' : 'مشاهده همه')}</a>
      {/if}
    </header>
    <div class="sbigrow-grid">
      {#each list as card, index (card.slug ?? card.id ?? index)}
        <StoreWideTile {card} {locale} {index} size="lg" />
      {/each}
    </div>
  </section>
{/if}
