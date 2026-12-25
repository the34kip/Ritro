<script lang="ts">
  /**
   * Release 105: one Steam-store-style row of cards with a heading, a
   * «مشاهده همه» link and a horizontal carousel. Release 106: the cards inside are portrait
   * 2:3 tiles again, so the track uses tile-sized slots. The arrows sit at the row edges
   * (Steam style), square and matte, and scroll the shelf by a full page; the row also
   * scrolls by swipe on a phone. Vertical wheel always scrolls the page.
   */
  import SteamCard from '$lib/components/SteamCard.svelte';
  import type { FeedCard } from '$lib/api';

  let {
    id = 'row',
    eyebrow = '',
    title = '',
    items = [] as FeedCard[],
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    moreHref = '',
    moreLabel = '',
    empty = '',
    locale = 'fa',
    overlay = ''
  } = $props();

  let track: HTMLDivElement | undefined = $state();
  let shown = $derived((items ?? []).slice(0, 12));

  function slide(direction: number) {
    if (!track) return;
    const step = Math.max(320, Math.round(track.clientWidth));
    // direction 1 = next/advance in reading order, -1 = previous.
    // In an RTL track scrollLeft starts at 0 and goes negative toward the next cards,
    // so advancing needs a negative left delta there; in LTR it needs a positive one.
    const rtl = typeof window !== 'undefined' && getComputedStyle(track).direction === 'rtl';
    const reduce = typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    track.scrollBy({ left: (rtl ? -1 : 1) * direction * step, behavior: reduce ? 'auto' : 'smooth' });
  }
</script>

<section class="srow" id={id} aria-labelledby={`${id}-title`}>
  <header class="section-head">
    <div class="titles">
      {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
      <h2 id={`${id}-title`}>{title}</h2>
    </div>
    <div class="srow-tools">
      {#if moreHref}
        <a class="more" href={moreHref}>{moreLabel || (locale === 'en' ? 'View all' : 'مشاهده همه')}</a>
      {/if}
    </div>
  </header>

  {#if shown.length}
    <div class="srow-stage">
      <div class="srow-track" bind:this={track}>
        {#each shown as card, index (card.id ?? card.slug ?? index)}
          <SteamCard {card} {index} {saved} {signedIn} {onToggle} {locale} {overlay} />
        {/each}
      </div>
      {#if shown.length > 1}
        <button class="srow-arrow prev" type="button" onclick={() => slide(-1)} aria-label={locale === 'en' ? 'Previous cards' : 'کارت های قبلی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-right.png" width="14" height="14" alt="" aria-hidden="true" />
        </button>
        <button class="srow-arrow next" type="button" onclick={() => slide(1)} aria-label={locale === 'en' ? 'Next cards' : 'کارت های بعدی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-left.png" width="14" height="14" alt="" aria-hidden="true" />
        </button>
      {/if}
    </div>
  {:else}
    <p class="muted">{empty || (locale === 'en' ? 'Nothing here yet.' : 'هنوز چیزی در این بخش نیست')}</p>
  {/if}
</section>

<style>
  .srow{min-width:0}
  .srow-tools{display:flex;align-items:center;gap:var(--s1);flex:none}
  .srow-stage{position:relative;display:block;min-width:0}
  .srow-stage > .srow-arrow{position:absolute;top:50%;transform:translateY(-50%);z-index:12;width:34px;height:60px;display:grid;place-items:center;padding:0;background:rgba(0,0,0,.78);border:1px solid var(--gd-line-2,#2c2c2c);color:#fff;cursor:pointer;transition:background .14s ease,border-color .14s ease}
  .srow-stage > .srow-arrow.prev{inset-inline-start:0}
  .srow-stage > .srow-arrow.next{inset-inline-end:0}
  .srow-stage > .srow-arrow:hover{background:#121212;border-color:#4a4a4a}
  .srow-stage > .srow-arrow:active{background:#0b0b0b}
  .srow-arrow .px-icon{width:14px;height:14px;filter:brightness(0) invert(1)}
  .srow-arrow:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
  /* The icons are drawn for RTL (prev points right, next points left); mirror them in LTR. */
  :global([dir="ltr"]) .srow-arrow .px-icon{transform:scaleX(-1)}
  .srow-track{display:flex;gap:calc(var(--s2) + 8px);overflow-x:auto;overflow-y:hidden;overscroll-behavior-y:auto;touch-action:pan-x pan-y;overflow-anchor:none;padding-bottom:var(--s2);scrollbar-width:none}
  .srow-track::-webkit-scrollbar{display:none}
  .srow-track > :global(.scard){flex:0 0 clamp(140px,12.5vw,176px)}
  @media (max-width:700px){
    .srow-track > :global(.scard){flex-basis:clamp(128px,39vw,156px)}
  }
  @media (hover:none) and (pointer:coarse){
    .srow-stage > .srow-arrow{width:30px;height:52px}
  }
</style>
