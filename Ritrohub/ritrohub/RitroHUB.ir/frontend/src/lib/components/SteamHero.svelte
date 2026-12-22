<script lang="ts">
  /**
   * The featured block at the top of the homepage (release 112): the 2:3 poster on the
   * inline-start side (right in Persian), the kind word, title, labels and actions right
   * beside it in a capped column, and the side list as 5 compact horizontal rows with
   * ~56px 2:3 thumbnails filling the remaining width at the same height as the poster.
   * On a phone the poster sits on top with the title below it and 3 side rows. Square
   * corners, no shadow, the site accent on labels and hover; hover effects only on
   * hover-capable devices.
   */
  import SaveButton from '$lib/components/SaveButton.svelte';
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle } from '$lib/display';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';

  let {
    featured,
    side = [] as FeedCard[],
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    locale = 'fa'
  }: {
    featured: FeedCard;
    side?: FeedCard[];
    saved?: Record<string, boolean>;
    signedIn?: boolean;
    onToggle?: ((slug: string) => void) | null;
    locale?: 'fa' | 'en';
  } = $props();

  let broken = $state(false);
  let href = $derived(listingPath(featured));
  let coverOk = $derived(Boolean(featured.cover) && !broken);
  let adultHidden = $derived(adultBlurred(featured.is_adult, featured.cover));
  let isSaved = $derived(saved[featured.slug ?? ''] ?? Boolean(featured.in_library ?? featured.favourite));
  let shownSide = $derived((side ?? []).slice(0, 5));
  let featuredTitle = $derived(displayTitle(featured.title));
  let hasRating = $derived(Number(featured.rating_count ?? 0) > 0 && Number(featured.rating_avg ?? 0) > 0);

  const KIND_EN: Record<string, string> = {
    game: 'Game', featured: 'Featured', mod: 'Mod',
    localization: 'Persian localization', tool: 'Tool'
  };
  function kindOf(card: FeedCard): string {
    if (locale === 'en') return KIND_EN[card.kind] ?? card.kind_label ?? card.kind ?? '';
    return (card.kind_label ?? '').trim() || card.kind || '';
  }
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  function sizeLabel(card: FeedCard): string {
    if (card.file_size_label) return String(card.file_size_label);
    if (card.version) return `${locale === 'en' ? 'v' : 'نسخه'} ${card.version}`;
    return '';
  }
  function labelLine(card: FeedCard): string {
    const bits: string[] = [];
    if (sizeLabel(card)) bits.push(sizeLabel(card));
    bits.push(locale === 'en' ? `${fa(Number(card.download_count ?? 0))} downloads` : `${fa(Number(card.download_count ?? 0))} دانلود`);
    return bits.join(locale === 'en' ? ' · ' : '، ');
  }
</script>

<section class="shero" aria-labelledby="shero-title">
  <a class="shero-poster" class:adult-host={adultHidden} href={href} title={featuredTitle}
     onclick={(event) => adultClickReveal(featured.is_adult, featured.cover, event)}>
    {#if coverOk}
      <img class:adult-blur={adultHidden} src={featured.cover} alt="" loading="eager" decoding="async" fetchpriority="high"
           onerror={() => (broken = true)} />
      {#if adultHidden}<span class="shero-badge">محتوای +۱۸</span>{/if}
    {:else}
      <span class="shero-letter">{initialFor(featured.title)}</span>
    {/if}
    <span class="shero-hover">{locale === 'en' ? 'View page' : 'مشاهده'}</span>
    <span class="shero-edge" aria-hidden="true"></span>
  </a>

  <div class="shero-info">
    <div class="shero-head">
      <span class="eyebrow">{locale === 'en' ? 'FEATURED' : 'ویژه'}</span>
      {#if kindOf(featured)}<span class="shero-kind"><KindWord kind={featured.kind} label={kindOf(featured)} {locale} height={14} /></span>{/if}
    </div>
    <h2 id="shero-title" class="shero-title"><a href={href}>{featuredTitle}</a></h2>
    <div class="shero-labels">
      {#if sizeLabel(featured)}<span class="shero-accent">{sizeLabel(featured)}</span>{/if}
      {#if hasRating}
        <StarRating avg={Number(featured.rating_avg ?? 0)} count={Number(featured.rating_count ?? 0)}
                    size={13} variant="number" />
      {/if}
      <span class="shero-dl">{locale === 'en' ? `${fa(Number(featured.download_count ?? 0))} downloads` : `${fa(Number(featured.download_count ?? 0))} دانلود`}</span>
    </div>
    <div class="shero-actions">
      <a class="btn" href={href}>{locale === 'en' ? 'View page' : 'مشاهده صفحه'}</a>
      {#if signedIn}
        <SaveButton active={isSaved} size={15}
                    label={isSaved
                      ? (locale === 'en' ? `Remove ${featuredTitle} from library` : `«${featuredTitle}» رو از کتابخانه بردار`)
                      : (locale === 'en' ? `Save ${featuredTitle} to library` : `«${featuredTitle}» رو ذخیره کن`)}
                    onToggle={() => onToggle?.(featured.slug ?? '')} />
      {:else}
        <SaveButton active={false} size={15} href="/auth"
                    label={locale === 'en' ? 'Sign in to save' : 'برای ذخیره کردن وارد شو'} />
      {/if}
    </div>
  </div>

  {#if shownSide.length}
    <aside class="shero-side" aria-label={locale === 'en' ? 'Featured items' : 'موارد ویژه'}>
      {#each shownSide as card, index (card.id ?? card.slug ?? index)}
        {@const sideTitle = displayTitle(card.title)}
        <a class="shero-side-item" href={listingPath(card)} title={sideTitle}>
          <span class="shero-side-thumb">
            {#if card.cover}
              <img src={card.cover} alt="" loading="lazy" decoding="async"
                   class:adult-blur={adultBlurred(card.is_adult, card.cover)}
                   onclick={(event) => adultClickReveal(card.is_adult, card.cover, event)} />
            {:else}
              <span class="shero-side-letter">{initialFor(card.title)}</span>
            {/if}
          </span>
          <span class="shero-side-text">
            <span class="shero-side-title">{sideTitle}</span>
            <span class="shero-side-label">{labelLine(card)}</span>
          </span>
        </a>
      {/each}
    </aside>
  {/if}
</section>

<style>
  /* Release 112: the featured block is one tight band beside the poster. The poster is a
     2:3 frame on the inline-start (right in Persian), the info column sits right next to it
     at a capped width so the title never floats away, and the side list fills the rest as
     5 horizontal rows with ~56px 2:3 thumbs, the same height as the poster. */
  .shero{display:grid;grid-template-columns:auto minmax(240px,340px) minmax(0,1fr);gap:var(--s3);align-items:start;background:var(--surface-2);padding:var(--s2);min-width:0}
  .shero-poster{position:relative;display:block;width:clamp(280px,24vw,288px);aspect-ratio:2/3;align-self:start;overflow:hidden;background:var(--paper)}
  .shero-poster img{width:100%;height:100%;object-fit:cover;object-position:center top;display:block;transition:transform .22s var(--ease-out),filter .22s ease}
  .shero-letter{display:grid;place-items:center;width:100%;height:100%;background:var(--paper);font-family:var(--face-display);font-weight:800;font-size:var(--fs-h1);color:var(--accent)}
  .shero-badge{position:absolute;inset-block-start:0;inset-inline-start:0;padding:3px 7px;background:var(--paper);color:var(--ink);font-size:var(--fs-cap);line-height:1.5}
  .shero-hover{position:absolute;inset-block-end:0;inset-inline-start:0;padding:4px 8px;background:var(--k-80);color:var(--accent);font-size:var(--fs-cap);font-weight:700;line-height:1.5;opacity:0;transition:opacity .16s ease}
  .shero-edge{position:absolute;inset-inline:0;inset-block-end:0;height:3px;background:var(--accent);transform:scaleX(0);transform-origin:center;transition:transform .16s ease}
  .shero-info{display:flex;flex-direction:column;justify-content:center;gap:var(--s3);min-width:0;padding:var(--s2) var(--s1);overflow:hidden}
  .shero-head{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
  .shero-kind{display:inline-flex;align-items:center;padding:2px 6px;background:var(--surface-3);color:var(--ink);font-size:var(--fs-cap);line-height:1.6}
  .shero-title{font-family:var(--face-display);font-weight:800;font-size:var(--fs-h1);line-height:var(--lh-tight);color:var(--ink);overflow-wrap:anywhere}
  .shero-title a{transition:color .16s ease}
  .shero-labels{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:var(--fs-cap);line-height:1.5;color:var(--w-56)}
  .shero-accent{color:var(--accent);font-weight:700}
  .shero-dl{color:var(--w-56)}
  .shero-actions{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
  .shero-side{display:flex;flex-direction:column;gap:2px;min-width:0;align-self:stretch;overflow:hidden}
  .shero-side-item{display:flex;align-items:center;gap:var(--s2);padding:3px 4px;background:var(--surface-2);min-width:0;transition:background .16s ease,transform .18s var(--ease-out)}
  .shero-side-thumb{flex:none;width:56px;aspect-ratio:2/3;overflow:hidden;background:var(--paper);display:block}
  .shero-side-thumb img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .2s var(--ease-out)}
  .shero-side-letter{display:grid;place-items:center;width:100%;height:100%;font-family:var(--face-display);font-weight:800;font-size:var(--fs-meta);color:var(--accent)}
  .shero-side-text{display:grid;gap:1px;min-width:0}
  .shero-side-title{font-family:var(--face-display);font-weight:700;font-size:var(--fs-cap);line-height:1.4;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;transition:color .16s ease}
  .shero-side-label{font-size:11px;line-height:1.5;color:var(--accent);font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  @media (hover:hover) and (prefers-reduced-motion: no-preference){
    /* a slow breath on the poster: alive, not busy; it pauses while the pointer is on the block */
    .shero-poster{animation:sh-float 7s ease-in-out infinite alternate}
    .shero:hover .shero-poster{animation-play-state:paused}
  }
  @keyframes sh-float{from{transform:translateY(0)}to{transform:translateY(-5px)}}
  @media (hover:hover){
    .shero-poster:hover img{transform:scale(1.06);filter:brightness(1.1)}
    .shero-poster:hover .shero-hover{opacity:1}
    .shero-poster:hover .shero-edge{transform:scaleX(1)}
    .shero-title a:hover,.shero-title a:focus-visible{color:var(--accent)}
    .shero-side-item:hover{background:var(--surface-3);transform:translateX(-3px)}
    .shero-side-item:hover .shero-side-thumb img:not(.adult-blur){transform:scale(1.09)}
    .shero-side-item:hover .shero-side-title{color:var(--accent)}
  }
  .shero-side-item:active{transform:scale(.985)}
  @media (max-width:1000px){
    .shero{grid-template-columns:auto minmax(0,1fr)}
    .shero-poster{width:clamp(230px,26vw,280px)}
    .shero-side{grid-column:1/-1;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px}
    .shero-side-thumb{width:52px}
  }
  @media (max-width:620px){
    .shero{grid-template-columns:minmax(0,1fr);gap:var(--s2)}
    .shero-poster{width:min(100%,240px);aspect-ratio:2/3}
    .shero-info{padding:0;gap:var(--s2);justify-content:flex-start}
    .shero-side{grid-template-columns:minmax(0,1fr)}
    .shero-side-thumb{width:48px}
    .shero-side-item:nth-child(n+4){display:none}
  }
  @media (prefers-reduced-motion:reduce){
    .shero-poster,.shero-poster img,.shero-hover,.shero-edge,.shero-title a,.shero-side-item,.shero-side-thumb img,.shero-side-title{transition:none;animation:none}
    .shero-poster:hover img{transform:none}
    .shero-side-item:hover,.shero-side-item:active{transform:none}
    .shero-side-item:hover .shero-side-thumb img{transform:none}
  }
</style>
