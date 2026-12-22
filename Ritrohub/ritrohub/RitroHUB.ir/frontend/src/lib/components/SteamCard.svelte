<script lang="ts">
  /**
   * Release 106: the homepage row card is the portrait 2:3 tile again (the pre-90 tile
   * look): the cover fills a 2:3 tile on the black ground, the title sits under it with
   * readable spacing (displayTitle: «HollowKnight:SilkSong» reads «Hollow Knight: Silk
   * Song» without touching stored data), then a clean rating line (pixel star + number) and
   * a meta line with the size and the download count (the download count hides on narrow
   * phones so the size never truncates). Square corners, the site accent; hover effects
   * only on hover-capable devices and fast (160ms), no shadow, no rounding.
   */
  import SaveButton from '$lib/components/SaveButton.svelte';
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle } from '$lib/display';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';
  import { reveal } from '$lib/reveal';

  let {
    card,
    index = 0,
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    locale = 'fa'
  }: {
    card: FeedCard;
    index?: number;
    saved?: Record<string, boolean>;
    signedIn?: boolean;
    onToggle?: ((slug: string) => void) | null;
    locale?: 'fa' | 'en';
  } = $props();

  let broken = $state(false);
  let href = $derived(listingPath(card));
  let coverOk = $derived(Boolean(card.cover) && !broken);
  let adultHidden = $derived(adultBlurred(card.is_adult, card.cover));
  let isSaved = $derived(saved[card.slug ?? ''] ?? Boolean(card.in_library ?? card.favourite));
  let title = $derived(displayTitle(card.title));

  const KIND_EN: Record<string, string> = {
    game: 'Game', featured: 'Featured', mod: 'Mod',
    localization: 'Persian localization', tool: 'Tool'
  };
  function kindOf(): string {
    if (locale === 'en') return KIND_EN[card.kind] ?? card.kind_label ?? card.kind ?? '';
    return (card.kind_label ?? '').trim() || card.kind || '';
  }
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  let sizeLabel = $derived.by(() => {
    if (card.file_size_label) return String(card.file_size_label);
    if (card.version) return `${locale === 'en' ? 'v' : 'نسخه'} ${card.version}`;
    return '';
  });
  let downloadsLabel = $derived(
    locale === 'en'
      ? `${fa(Number(card.download_count ?? 0))} downloads`
      : `${fa(Number(card.download_count ?? 0))} دانلود`
  );
  let hasRating = $derived(Number(card.rating_count ?? 0) > 0 && Number(card.rating_avg ?? 0) > 0);
</script>

<article class="scard" use:reveal={Math.min(index, 5) * 55}>
  <a class="scard-capsule" class:adult-host={adultHidden} href={href} tabindex="-1" aria-hidden="true" title={title}
     onclick={(event) => adultClickReveal(card.is_adult, card.cover, event)}>
    {#if coverOk}
      <img class:adult-blur={adultHidden} src={card.cover} alt="" loading={index < 3 ? 'eager' : 'lazy'} decoding="async"
           fetchpriority={index < 2 ? 'high' : 'low'} onerror={() => (broken = true)} />
      {#if adultHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
      {#if card.ai_made}<span class="ai-corner">ساخته شده با هوش مصنوعی</span>{/if}
      {#if card.is_paid && card.price_toman}<span class="paid-corner">پولی — {Number(card.price_toman).toLocaleString('en-US')} تومان</span>{/if}
    {:else}
      <span class="scard-letter">{initialFor(card.title)}</span>
    {/if}
    {#if kindOf()}<span class="scard-badge"><KindWord kind={card.kind} label={kindOf()} {locale} height={14} /></span>{/if}
    <span class="scard-hover">{locale === 'en' ? 'View page' : 'مشاهده'}</span>
    <span class="scard-edge" aria-hidden="true"></span>
  </a>

  <div class="scard-body">
    <a class="scard-title" href={href}>{title}</a>
    {#if hasRating}
      <div class="scard-rating">
        <StarRating avg={Number(card.rating_avg ?? 0)} count={Number(card.rating_count ?? 0)}
                    size={12} variant="number" />
      </div>
    {/if}
    <div class="scard-meta">
      <div class="scard-meta-lines">
        {#if sizeLabel}
          <span class="scard-size"><bdi dir="auto">{sizeLabel}</bdi></span>
        {/if}
        <span class="scard-dl"><bdi dir="auto">{downloadsLabel}</bdi></span>
      </div>
      <span class="scard-save">
        {#if signedIn}
          <SaveButton active={isSaved} size={14}
                      label={isSaved
                        ? (locale === 'en' ? `Remove ${title} from library` : `«${title}» رو از کتابخانه بردار`)
                        : (locale === 'en' ? `Save ${title} to library` : `«${title}» رو ذخیره کن`)}
                      onToggle={() => onToggle?.(card.slug ?? '')} />
        {:else}
          <SaveButton active={false} size={14} href="/auth"
                      label={locale === 'en' ? 'Sign in to save' : 'برای ذخیره کردن وارد شو'} />
        {/if}
      </span>
    </div>
  </div>
</article>

<style>
  .scard{min-width:0;display:flex;flex-direction:column;gap:6px;background:var(--surface-2);transition:background .16s ease}
  .scard-capsule{position:relative;display:block;width:100%;aspect-ratio:2/3;overflow:hidden;background:var(--paper);transition:transform .18s var(--ease-out)}
  .scard:active .scard-capsule{transform:scale(.985)}
  .scard-capsule:after{content:"";position:absolute;inset:0;z-index:1;background:linear-gradient(to top,var(--k-80),transparent 58%);opacity:0;transition:opacity .18s ease;pointer-events:none}
  .scard-capsule img{width:100%;height:100%;object-fit:cover;object-position:center top;display:block;transition:transform .2s var(--ease-out),filter .2s ease}
  .scard-letter{display:grid;place-items:center;width:100%;height:100%;background:var(--paper);font-family:var(--face-display);font-weight:800;font-size:var(--fs-h1);color:var(--accent)}
  .scard-badge{position:absolute;z-index:2;inset-block-start:0;inset-inline-start:0;padding:3px 7px;background:var(--paper);color:var(--ink);font-size:var(--fs-cap);line-height:1.5}
  .scard-hover{position:absolute;z-index:2;inset-block-start:0;inset-inline-end:0;padding:4px 8px;background:var(--k-80);color:var(--accent);font-size:var(--fs-cap);font-weight:700;line-height:1.5;opacity:0;transition:opacity .18s ease}
  .scard-edge{position:absolute;z-index:2;inset-inline:0;inset-block-end:0;height:3px;background:var(--accent);transform:scaleX(0);transform-origin:center;transition:transform .2s var(--ease-out)}
  .scard-body{display:grid;gap:4px;padding:0 8px 8px;min-width:0}
  .scard-title{font-family:var(--face-display);font-weight:700;font-size:var(--fs-meta);line-height:1.45;color:var(--ink);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;transition:color .16s ease}
  .scard-rating{display:flex;align-items:center;min-height:20px}
  .scard-meta{display:flex;align-items:flex-start;gap:5px;min-width:0;font-size:var(--fs-cap);line-height:1.5;color:var(--w-56)}
  .scard-meta-lines{display:grid;gap:1px;min-width:0;flex:1 1 auto}
  .scard-size,.scard-dl{display:block;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .scard-size{color:var(--accent);font-weight:700}
  .scard-save{margin-inline-start:auto;flex:none;display:inline-flex;align-items:center}
  @media (hover:hover){
    .scard:hover{background:var(--surface-3)}
    .scard:hover .scard-capsule img{transform:scale(1.06);filter:brightness(1.1)}
    .scard:hover .scard-capsule:after{opacity:1}
    .scard:hover .scard-title{color:var(--accent)}
    .scard:hover .scard-rating{animation:sc-pop .32s var(--ease-out)}
    .scard:hover .scard-edge{transform:scaleX(1)}
    .scard:hover .scard-hover{opacity:1}
  }
  @keyframes sc-pop{0%{transform:scale(1)}45%{transform:scale(1.14)}100%{transform:scale(1)}}
  @media (prefers-reduced-motion:reduce){
    .scard,.scard-capsule,.scard-capsule:after,.scard-capsule img,.scard-hover,.scard-edge,.scard-title{transition:none}
    .scard:hover .scard-capsule img{transform:none}
    .scard:hover .scard-rating{animation:none}
    .scard:active .scard-capsule{transform:none}
  }
</style>
