<script lang="ts">
  /**
   * Release 105: one Steam-store-style row of cards with a heading, a
   * «مشاهده همه» link and a horizontal carousel. Release 106: the cards inside are portrait
   * 2:3 tiles again, so the track uses tile-sized slots. The arrows scroll the track; the row
   * also scrolls by swipe on a phone. Square corners, pixel arrows, the site's own tokens.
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
    const step = Math.max(300, Math.round(track.clientWidth * 0.75));
    // direction 1 = next/advance in reading order, -1 = previous.
    // In an RTL track scrollLeft starts at 0 and goes negative toward the next cards,
    // so advancing needs a negative left delta there; in LTR it needs a positive one.
    const rtl = typeof window !== 'undefined' && getComputedStyle(track).direction === 'rtl';
    track.scrollBy({ left: (rtl ? -1 : 1) * direction * step, behavior: 'smooth' });
  }
</script>

<section class="srow" id={id} aria-labelledby={`${id}-title`}>
  <header class="section-head">
    <div class="titles">
      {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
      <h2 id={`${id}-title`}>{title}</h2>
    </div>
    <div class="srow-tools">
      {#if shown.length > 1}
        <button class="srow-arrow prev" type="button" onclick={() => slide(-1)} aria-label={locale === 'en' ? 'Previous cards' : 'کارت‌های قبلی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-right.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </button>
        <button class="srow-arrow next" type="button" onclick={() => slide(1)} aria-label={locale === 'en' ? 'Next cards' : 'کارت‌های بعدی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-left.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </button>
      {/if}
      {#if moreHref}
        <a class="more" href={moreHref}>{moreLabel || (locale === 'en' ? 'View all' : 'مشاهده همه')}</a>
      {/if}
    </div>
  </header>

  {#if shown.length}
    <div class="srow-track" bind:this={track}>
      {#each shown as card, index (card.id ?? card.slug ?? index)}
        <SteamCard {card} {index} {saved} {signedIn} {onToggle} {locale} {overlay} />
      {/each}
    </div>
  {:else}
    <p class="muted">{empty || (locale === 'en' ? 'Nothing here yet.' : 'هنوز چیزی این بخش نیست')}</p>
  {/if}
</section>

<style>
  .srow{min-width:0}
  .srow-tools{display:flex;align-items:center;gap:var(--s1);flex:none}
  .srow-arrow{display:grid;place-items:center;width:30px;height:30px;padding:0;background:var(--surface-2);cursor:pointer;transition:background .14s ease,transform .14s var(--ease-out)}
  .srow-arrow:hover{background:var(--surface-3);transform:scale(1.06)}
  .srow-arrow:active{transform:scale(.92)}
  @media (prefers-reduced-motion:reduce){
    .srow-arrow:hover,.srow-arrow:active{transform:none}
  }
  .srow-arrow:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
  /* The icons are drawn for RTL (prev points right, next points left); mirror them in LTR. */
  :global([dir="ltr"]) .srow-arrow .px-icon{transform:scaleX(-1)}
  .srow-track{display:flex;gap:var(--s2);overflow-x:auto;scroll-snap-type:x proximity;padding-bottom:var(--s2);scrollbar-width:none}
  .srow-track::-webkit-scrollbar{display:none}
  .srow-track > :global(.scard){flex:0 0 clamp(140px,12.5vw,176px);scroll-snap-align:start}
  @media (max-width:700px){
    .srow-track > :global(.scard){flex-basis:clamp(128px,39vw,156px)}
  }
</style>
