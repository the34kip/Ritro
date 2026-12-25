<script lang="ts">
  /**
   * (b) Steam-style boxed shelf: a matte box with a title, a short subtitle, a «مشاهده همه»
   * link, three wide 16:9 tiles per page (two on tablet, one on a phone), square arrows at
   * the edges and pager dots. No discounts or prices: the tiles carry the file size (حجم),
   * the kind and the download count, and the button words say «دانلود».
   */
  import { onMount } from 'svelte';
  import StoreWideTile from '$lib/components/StoreWideTile.svelte';
  import type { FeedCard } from '$lib/api';

  let {
    id = 'sbox',
    title = '',
    subtitle = '',
    chip = '',
    eyebrow = '',
    items = [] as FeedCard[],
    moreHref = '',
    moreLabel = '',
    locale = 'fa'
  }: {
    id?: string;
    title?: string;
    subtitle?: string;
    chip?: string;
    eyebrow?: string;
    items?: FeedCard[];
    moreHref?: string;
    moreLabel?: string;
    locale?: 'fa' | 'en';
  } = $props();

  let per = $state(3);
  let page = $state(0);
  let list = $derived(Array.isArray(items) ? items : []);
  let pageCount = $derived(Math.max(1, Math.ceil(list.length / per)));
  let shown = $derived(list.slice(page * per, page * per + per));

  $effect(() => {
    if (page > pageCount - 1) page = Math.max(0, pageCount - 1);
  });

  onMount(() => {
    const pick = () => {
      const w = window.innerWidth;
      const next = w <= 560 ? 1 : w <= 900 ? 2 : 3;
      if (next !== per) {
        per = next;
        page = 0;
      }
    };
    pick();
    window.addEventListener('resize', pick);
    return () => window.removeEventListener('resize', pick);
  });

  function go(delta: number) {
    page = (page + delta + pageCount) % pageCount;
  }
</script>

<section class="sbox" id={id} aria-labelledby={`${id}-title`}>
  <header class="sbox-head">
    <div class="sbox-titles">
      {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
      <h2 id={`${id}-title`}>{title}</h2>
      {#if chip}<span class="sbigrow-chip">{chip}</span>{/if}
      {#if subtitle}<p>{subtitle}</p>{/if}
    </div>
    {#if moreHref}
      <a class="sbox-more" href={moreHref}>{moreLabel || (locale === 'en' ? 'View all' : 'مشاهده همه')}</a>
    {/if}
  </header>

  {#if shown.length}
    <div class="sbox-stage">
      <div class="sbox-grid">
        {#each shown as card, index (card.slug ?? card.id ?? index)}
          <StoreWideTile {card} {locale} index={page * per + index} size="lg" />
        {/each}
      </div>
      {#if pageCount > 1}
        <button class="sstore-arrow prev" type="button" onclick={() => go(-1)}
                aria-label={locale === 'en' ? 'Previous' : 'قبلی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-right.png"
               width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </button>
        <button class="sstore-arrow next" type="button" onclick={() => go(1)}
                aria-label={locale === 'en' ? 'Next' : 'بعدی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-left.png"
               width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </button>
      {/if}
    </div>
    {#if pageCount > 1}
      <div class="sstore-dots" role="tablist" aria-label={locale === 'en' ? 'Pages' : 'صفحه ها'}>
        {#each Array(pageCount) as _, i (i)}
          <button type="button" class:is-active={i === page} onclick={() => (page = i)}
                  aria-label={locale === 'en' ? `Page ${i + 1}` : `صفحه ${i + 1}`}></button>
        {/each}
      </div>
    {/if}
  {/if}
</section>
