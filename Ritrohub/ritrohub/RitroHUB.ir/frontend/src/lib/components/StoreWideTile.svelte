<script lang="ts">
  /**
   * Store-front wide 16:9 tile: the cover fills the frame exactly (no spill, no growth),
   * the title and the file size / download line sit on a matte scrim at the bottom, the
   * rating star sits in the corner of the art. Square corners, no shadow, nothing
   * price-shaped: games are free downloads, so the footer carries the size (حجم), the
   * kind and the download count. Only mod covers keep the big «مود» word.
   */
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle, normalizeSize } from '$lib/display';
  import { cardArt } from '$lib/cardArt';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';

  let {
    card,
    locale = 'fa',
    index = 0,
    size = 'md'
  }: {
    card: FeedCard & Record<string, any>;
    locale?: 'fa' | 'en';
    index?: number;
    size?: 'sm' | 'md' | 'lg';
  } = $props();

  const RITRO_IMG = 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main';
  let broken = $state(false);
  let href = $derived(listingPath(card));
  let art = $derived(cardArt(card, locale));
  let appid = $derived(String((card as any)?.steam_appid ?? (card as any)?.steam?.appid ?? '').replace(/\D/g, ''));
  // Wide 16:9 tiles show the game's landscape Steam hero; portrait covers stay 2:3.
  let imageCandidates = $derived.by(() => {
    const out: string[] = [];
    if (appid) out.push(`${RITRO_IMG}/heroes/steam/${appid}.webp`);
    const own = art.image || card.cover || '';
    if (own && !out.includes(own)) out.push(own);
    return out;
  });
  let imageIdx = $state(0);
  let image = $derived(imageCandidates[imageIdx] || '');
  let coverOk = $derived(Boolean(image) && !broken);
  let adultHidden = $derived(adultBlurred(card.is_adult, image));
  let title = $derived(displayTitle(card.title));
  let hasRating = $derived(Number(card.rating_count ?? 0) > 0 && Number(card.rating_avg ?? 0) > 0);

  const KIND_EN: Record<string, string> = {
    game: 'Game', featured: 'Featured', mod: 'Mod',
    localization: 'Persian localization', tool: 'Tool'
  };
  let kindText = $derived(locale === 'en'
    ? (KIND_EN[card.kind] ?? card.kind_label ?? card.kind ?? '')
    : ((card.kind_label ?? '').trim() || card.kind || ''));
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  let dlLabel = $derived(locale === 'en'
    ? `${fa(Number(card.download_count ?? 0))} downloads`
    : `${fa(Number(card.download_count ?? 0))} دانلود`);
  let sizeLabel = $derived((card.file_size_label ?? '').trim() ? normalizeSize(card.file_size_label) : '');
</script>

<a class="swt swt-{size}" href={href} title={title}
   onclick={(event) => adultClickReveal(card.is_adult, image, event)}>
  <span class="swt-media" class:has-overlay={art.overlay}>
    {#if coverOk}
      <img class:adult-blur={adultHidden} src={image} alt="" loading={index < 2 ? 'eager' : 'lazy'}
           decoding="async" onerror={() => { if (imageIdx < imageCandidates.length - 1) imageIdx += 1; else broken = true; }} />
    {:else}
      <span class="swt-letter">{initialFor(card.title)}</span>
    {/if}
    {#if art.overlay && art.label}<span class="swt-overlay" dir="auto">{art.label}</span>{/if}
    {#if card.is_adult && adultHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
    {#if kindText && !art.overlay}
      <span class="swt-kind"><KindWord kind={card.kind} label={kindText} {locale} height={11} /></span>
    {/if}
    {#if hasRating}
      <span class="swt-star">
        <StarRating avg={Number(card.rating_avg ?? 0)} count={Number(card.rating_count ?? 0)}
                    size={15} variant="number" />
      </span>
    {/if}
    <span class="swt-shade" aria-hidden="true"></span>
    <span class="swt-body">
      <b class="swt-title" dir="auto">{title}</b>
      <span class="swt-meta">
        {#if sizeLabel}<em><bdi dir="auto">{sizeLabel}</bdi></em>{/if}
        <span><bdi dir="auto">{dlLabel}</bdi></span>
      </span>
    </span>
  </span>
</a>
