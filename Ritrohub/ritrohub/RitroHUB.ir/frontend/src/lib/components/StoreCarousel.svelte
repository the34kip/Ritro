<script lang="ts">
  /**
   * (a) Steam-style featured carousel: big 2:3 tiles, three per page on desktop (two on
   * tablet, one on a phone), square arrows at the edges, pager dots, and a matte hover
   * panel over the cover with the title, rating line, tags and a «دانلود» button.
   * Only mods keep the big «مود» word; everything else is a plain Steam-like cover.
   */
  import { onMount } from 'svelte';
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle, normalizeSize } from '$lib/display';
  import { cardArt } from '$lib/cardArt';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';

  let {
    items = [] as FeedCard[],
    title = '',
    eyebrow = '',
    moreHref = '',
    moreLabel = '',
    locale = 'fa'
  }: {
    items?: FeedCard[];
    title?: string;
    eyebrow?: string;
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

  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  const KIND_EN: Record<string, string> = {
    game: 'Game', featured: 'Featured', mod: 'Mod',
    localization: 'Persian localization', tool: 'Tool'
  };
  function kindOf(card: FeedCard): string {
    if (locale === 'en') return KIND_EN[card.kind] ?? card.kind_label ?? card.kind ?? '';
    return ((card.kind_label ?? '').trim() || card.kind || '');
  }
  function tagsOf(card: any): string[] {
    return Array.isArray(card?.tags) ? card.tags.filter(Boolean).slice(0, 4) : [];
  }
  function sizeOf(card: any): string {
    return (card?.file_size_label ?? '').trim() ? normalizeSize(card.file_size_label) : '';
  }
  function go(delta: number) {
    page = (page + delta + pageCount) % pageCount;
  }
</script>

<section class="sfeat" aria-labelledby="sfeat-title">
  <header class="swgrid-head">
    <div class="swgrid-titles">
      {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
      <h2 id="sfeat-title">{title}</h2>
    </div>
    {#if moreHref}
      <a class="sbox-more" href={moreHref}>{moreLabel || (locale === 'en' ? 'View all' : 'مشاهده همه')}</a>
    {/if}
  </header>

  {#if shown.length}
    <div class="sfeat-stage">
      <div class="sfeat-grid">
        {#each shown as card, index (card.slug ?? card.id ?? index)}
          {@const art = cardArt(card, locale)}
          {@const image = art.image || card.cover || ''}
          {@const titleText = displayTitle(card.title)}
          {@const href = listingPath(card)}
          {@const hasRating = Number(card.rating_count ?? 0) > 0 && Number(card.rating_avg ?? 0) > 0}
          <article class="sfeat-card">
            <a class="sfeat-media" href={href} title={titleText}
               onclick={(event) => adultClickReveal(card.is_adult, image, event)}>
              {#if image}
                <img class:adult-blur={adultBlurred(card.is_adult, image)} src={image} alt=""
                     loading={index < 2 ? 'eager' : 'lazy'} decoding="async" />
              {:else}
                <span class="sfeat-letter">{initialFor(card.title)}</span>
              {/if}
              {#if art.overlay && art.label}<span class="sfeat-overlay" dir="auto">{art.label}</span>{/if}
              {#if card.is_adult && adultBlurred(card.is_adult, image)}
                <span class="adult-badge">محتوای +۱۸</span>
              {/if}
              <span class="sfeat-base">
                <b dir="auto">{titleText}</b>
                <small>{#if kindOf(card)}<span>{kindOf(card)}</span>{/if}{#if sizeOf(card)} · <bdi dir="auto">{sizeOf(card)}</bdi>{/if}</small>
              </span>
              <span class="sfeat-panel">
                <b dir="auto">{titleText}</b>
                {#if hasRating}
                  <span class="sfeat-review">
                    <StarRating avg={Number(card.rating_avg ?? 0)} count={Number(card.rating_count ?? 0)}
                                size={16} variant="number" />
                    <em>{fa(Number(card.rating_count ?? 0))} {locale === 'en' ? 'ratings' : 'رأی'}</em>
                  </span>
                {/if}
                {#if kindOf(card)}
                  <span class="sfeat-review">
                    <KindWord kind={card.kind} label={kindOf(card)} {locale} height={12} />
                    {#if sizeOf(card)}<em><bdi dir="auto">{sizeOf(card)}</bdi></em>{/if}
                  </span>
                {/if}
                {#if tagsOf(card).length}
                  <span class="sfeat-tags">
                    {#each tagsOf(card) as tag, i (i)}<i dir="auto">{tag}</i>{/each}
                  </span>
                {/if}
                <span class="sfeat-cta">{locale === 'en' ? 'Download' : 'دانلود'}</span>
              </span>
            </a>
          </article>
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
      <div class="sstore-dots" role="tablist" aria-label={locale === 'en' ? 'Pages' : 'صفحه‌ها'}>
        {#each Array(pageCount) as _, i (i)}
          <button type="button" class:is-active={i === page} onclick={() => (page = i)}
                  aria-label={locale === 'en' ? `Page ${i + 1}` : `صفحه ${i + 1}`}></button>
        {/each}
      </div>
    {/if}
  {/if}
</section>
