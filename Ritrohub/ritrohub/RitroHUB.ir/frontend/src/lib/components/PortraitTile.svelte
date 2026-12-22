<script lang="ts">
  /**
   * Release 104: the one portrait 2:3 discovery tile (home top picks and rows).
   * Cover on the black page, no frame, two-line title, one meta line with kind, star
   * rating and the library bookmark. A flagged cover stays blurred behind a
   * «محتوای +۱۸» badge until the visitor reveals it.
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
  let coverOk = $derived(Boolean(card.cover) && !broken);
  let adultHidden = $derived(adultBlurred(card.is_adult, card.cover));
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

  const rankText = (value: number) =>
    Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
</script>

<article class="ptile">
  <a class="ptile-media" class:adult-host={adultHidden} href={href} aria-hidden="true" tabindex="-1" title={title}
     onclick={(event) => adultClickReveal(card.is_adult, card.cover, event)}>
    {#if coverOk}
      <img class:adult-blur={adultHidden} src={card.cover} alt="" loading={index < 4 ? 'eager' : 'lazy'} decoding="async"
           fetchpriority={index < 2 ? 'high' : 'low'}
           onerror={() => (broken = true)} />
      {#if adultHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
      {#if card.ai_made}<span class="ai-corner">ساخته شده با هوش مصنوعی</span>{/if}
      {#if card.is_paid && card.price_toman}<span class="paid-corner">پولی — {Number(card.price_toman).toLocaleString('en-US')} تومان</span>{/if}
    {:else}
      <span class="ptile-letter">{initialFor(card.title)}</span>
    {/if}
    {#if rank > 0}<span class="ptile-rank" aria-hidden="true">{rankText(rank)}</span>{/if}
  </a>

  <div class="ptile-body">
    <a class="ptile-title" href={href}>{title}</a>
    <div class="ptile-meta">
      <span class="ptile-kind"><KindWord kind={card.kind} label={kindOf()} {locale} height={13} /></span>
      {#if Number(card.rating_count ?? 0) > 0 && Number(card.rating_avg ?? 0) > 0}
        <span class="ptile-star">
          <StarRating avg={Number(card.rating_avg ?? 0)} count={Number(card.rating_count ?? 0)}
                      size={11} variant="number" />
        </span>
      {/if}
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
</style>
