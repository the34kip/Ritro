<script lang="ts">
  /**
   * Release 104: the one portrait 2:3 discovery tile (home top picks and rows).
   * Cover on the black page, no frame, two-line title, one meta line with kind and the
   * library bookmark. 22 Dec (owner 21:16): the rating star sits inside the cover corner
   * (corner plate, bigger) instead of under the title; the cover is placed absolutely in
   * its 2:3 frame with object-fit: cover so it never spills out or pushes a neighbour;
   * only mod covers keep the big white «مود» word (no genre/style overlay labels).
   * A flagged cover stays blurred behind a «محتوای +۱۸» badge until the visitor opens it.
   */
  import SaveButton from '$lib/components/SaveButton.svelte';
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle } from '$lib/display';
  import { cardArt } from '$lib/cardArt';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';

  let {
    card,
    rank = 0,
    index = 0,
    saved = {} as Record<string, boolean>,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    locale = 'fa'
  }: {
    card: FeedCard & { rank?: number };
    rank?: number;
    index?: number;
    saved?: Record<string, boolean>;
    signedIn?: boolean;
    onToggle?: ((slug: string) => void) | null;
    locale?: 'fa' | 'en';
  } = $props();

  let broken = $state(false);
  let href = $derived(listingPath(card));
  let art = $derived(cardArt(card, locale));
  let image = $derived(art.image || card.cover || '');
  let coverOk = $derived(Boolean(image) && !broken);
  let adultHidden = $derived(adultBlurred(card.is_adult, image));
  let isSaved = $derived(saved[card.slug ?? ''] ?? Boolean(card.in_library ?? card.favourite));

  const KIND_EN: Record<string, string> = {
    game: 'Game', featured: 'Featured', mod: 'Mod',
    localization: 'Persian localization', tool: 'Tool'
  };

  function kindOf(): string {
    if (locale === 'en') return KIND_EN[card.kind] ?? card.kind_label ?? card.kind ?? '';
    return (card.kind_label ?? '').trim() || card.kind || '';
  }

  let title = $derived(displayTitle(card.title));
  let hasRating = $derived(Number(card.rating_count ?? 0) > 0 && Number(card.rating_avg ?? 0) > 0);
  let appid = $derived(String((card as any).steam_appid ?? (card as any).steam?.appid ?? '').replace(/\D/g, ''));
  let canTrailer = $derived(Boolean(appid) && ['game', 'featured'].includes(String(card.kind ?? '')));
  let trailerOn = $state(false);
  let trailerUrl = $state('');
  let trailerTimer: ReturnType<typeof setTimeout> | null = null;
  function hoverStart() {
    if (!canTrailer || adultHidden || trailerOn || trailerTimer) return;
    const wanted = appid;
    trailerTimer = setTimeout(async () => {
      trailerTimer = null;
      if (!wanted) return;
      try {
        const res = await fetch(`/api/steam-movie/${wanted}`);
        if (!res.ok) return;
        const payload = await res.json();
        const url = String(payload?.url ?? '');
        if (url && /^https:\/\//i.test(url) && appid === wanted) { trailerUrl = url; trailerOn = true; }
      } catch { /* no trailer: the cover stays */ }
    }, 3000);
  }
  function hoverEnd() {
    if (trailerTimer) { clearTimeout(trailerTimer); trailerTimer = null; }
    trailerOn = false;
  }

  const rankText = (value: number) =>
    Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
</script>

<article class="ptile" onmouseenter={hoverStart} onmouseleave={hoverEnd}>
  <a class="ptile-media" class:adult-host={adultHidden} href={href} aria-hidden="true" tabindex="-1" title={title}
     onclick={(event) => adultClickReveal(card.is_adult, image, event)}>
    {#if coverOk}
      <img class:adult-blur={adultHidden} class:darkened={Boolean(art.overlay && art.label)} src={image} alt=""
           loading={index < 4 ? 'eager' : 'lazy'} decoding="async"
           fetchpriority={index < 2 ? 'high' : 'low'}
           onerror={() => (broken = true)} />
      {#if art.overlay && art.label}<span class="cc-overlay" dir="auto">{art.label}</span>{/if}
      {#if adultHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
      {#if card.ai_made}<span class="ai-corner">ساخته شده با هوش مصنوعی</span>{/if}
      {#if card.is_paid && card.price_toman}<span class="paid-corner">پولی — {Number(card.price_toman).toLocaleString('en-US')} تومان</span>{/if}
    {:else}
      <span class="ptile-letter">{initialFor(card.title)}</span>
    {/if}
    {#if trailerOn && trailerUrl}
      <video class="ptile-trailer" src={trailerUrl} muted autoplay loop playsinline preload="none"></video>
    {/if}
    {#if rank > 0}<span class="ptile-rank" aria-hidden="true">{rankText(rank)}</span>{/if}
  </a>

  <div class="ptile-body">
    {#if hasRating}
      <span class="ptile-rating" title={locale === 'en' ? `Rated ${Number(card.rating_avg ?? 0).toFixed(1)} of 5` : `امتیاز ${Number(card.rating_avg ?? 0).toFixed(1)} از ۵`}>
        <StarRating avg={Number(card.rating_avg ?? 0)} count={Number(card.rating_count ?? 0)}
                    size={15} variant="number" />
      </span>
    {/if}
    <a class="ptile-title" href={href}>{title}</a>
    <div class="ptile-meta">
      {#if !art.overlay}<span class="ptile-kind"><KindWord kind={card.kind} label={kindOf()} {locale} height={13} /></span>{/if}
      <span class="ptile-save">
        {#if signedIn}
          <SaveButton active={isSaved} size={15}
                      label={isSaved
                        ? (locale === 'en' ? `Remove ${card.title} from library` : `«${title}» رو از کتابخانه بردار`)
                        : (locale === 'en' ? `Save ${title} to library` : `«${title}» رو ذخیره کن`)}
                      onToggle={() => onToggle?.(card.slug ?? '')} />
        {:else}
          <SaveButton active={false} size={15} href="/auth"
                      label={locale === 'en' ? 'Sign in to save' : 'برای ذخیره کردن وارد شو'} />
        {/if}
      </span>
    </div>
  </div>
</article>

<style>
  .ptile-title{display:block;-webkit-line-clamp:unset;max-height:2.9em;overflow:hidden;overflow-wrap:anywhere}
  .ptile-rating{display:inline-flex;align-items:center;gap:4px;color:var(--w-72);font-size:var(--fs-cap);line-height:1.4}
  /* Steam trailer: a 16:9 landscape strip centred on the poster after 3s of hover. */
  .ptile-trailer{position:absolute;top:50%;left:0;width:100%;height:auto;aspect-ratio:16/9;transform:translateY(-50%);object-fit:cover;object-position:center;z-index:3;display:block;background:#000}
</style>
