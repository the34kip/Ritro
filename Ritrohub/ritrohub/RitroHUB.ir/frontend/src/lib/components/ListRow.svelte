<script lang="ts">
  /**
   * Release 104: the one list row of the directory, tags, library and related blocks —
   * a 64x96 (2:3) cover, one-line title, one meta line and the actions. A flagged cover
   * stays blurred behind a «محتوای +۱۸» badge until the visitor reveals it.
   * 22 Dec (owner 21:16): the rating star moved inside the cover corner and got bigger.
   */
  import SaveButton from '$lib/components/SaveButton.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import KindWord from '$lib/components/KindWord.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle, normalizeSize } from '$lib/display';
  import { adultBlurred, adultClickReveal } from '$lib/adult.svelte';
  import { cardCover } from '$lib/steamArt';

  export type RowItem = {
    id: number | string;
    slug?: string;
    title: string;
    kind?: string;
    kind_label?: string;
    summary?: string;
    cover?: string;
    version?: string;
    source_site_name?: string;
    file_size_label?: string;
    view_count?: number;
    download_count?: number;
    company?: { slug?: string; name?: string } | null;
    rating_avg?: number;
    rating_count?: number;
    in_library?: boolean;
    favourite?: boolean;
    is_adult?: boolean;
  is_paid?: boolean; price_toman?: number | null;
    is_paid?: boolean;
    price_toman?: number | null;
    images?: string[];
    url?: string;
    first_part_url?: string;
    first_part_hosted?: boolean;
    related_game?: { title?: string; name?: string } | null;
  };

  let {
    item,
    saved = false,
    signedIn = false,
    onToggle = null as ((slug: string) => void) | null,
    downloadHref = null as ((item: RowItem) => string) | null,
    onDownload = null as ((item: RowItem) => void) | null,
    locale = 'fa',
    eager = false
  }: {
    item: RowItem;
    saved?: boolean;
    signedIn?: boolean;
    onToggle?: ((slug: string) => void) | null;
    downloadHref?: ((item: RowItem) => string) | null;
    onDownload?: ((item: RowItem) => void) | null;
    locale?: 'fa' | 'en';
    eager?: boolean;
  } = $props();

  let broken = $state(false);
  let coverIdx = $state(0);
  let coverKey = $state('');
  let href = $derived(listingPath(item));
  let dl = $derived(downloadHref ? downloadHref(item) : '');
  let dlHosted = $derived(Boolean(item.first_part_hosted));
  let coverCandidates = $derived.by(() => {
    const out: string[] = [];
    for (const src of [cardCover(item as any), item.cover, ...(Array.isArray(item.images) ? item.images : [])]) {
      const text = String(src ?? '').trim();
      if (text && !out.includes(text)) out.push(text);
    }
    return out;
  });
  let coverSrc = $derived(coverCandidates[coverIdx] || '');
  let adultHidden = $derived(adultBlurred(item.is_adult, coverSrc));
  let coverOk = $derived(Boolean(coverSrc) && !broken);
  let cardLabel = $derived.by(() => {
    const kind = String(item.kind ?? '');
    if (kind === 'mod') return locale === 'en' ? 'Mod' : 'مود';
    if (kind === 'localization') return locale === 'en' ? 'Persian localization' : 'فارسی ساز';
    return '';
  });
  $effect(() => {
    const key = String(item.slug ?? item.id ?? '');
    if (key === coverKey) return;
    coverKey = key;
    coverIdx = 0;
    broken = false;
  });
  function nextCover() {
    if (coverIdx < coverCandidates.length - 1) coverIdx += 1;
    else broken = true;
  }
  let savedOn = $derived(saved || Boolean(item.in_library ?? item.favourite));
  let hasRating = $derived(Number(item.rating_count ?? 0) > 0 && Number(item.rating_avg ?? 0) > 0);

  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');

  let kindText = $derived((item.kind_label ?? '').trim() || item.kind || '');
  let metaBits = $derived.by(() => {
    const bits: string[] = [];
    if ((item.version ?? '').trim()) bits.push(`${locale === 'en' ? 'v' : 'نسخه'} ${String(item.version).trim()}`);
    if (item.related_game?.title) bits.push(`${locale === 'en' ? 'for' : 'برای'} ${item.related_game.title}`);
    if ((item.file_size_label ?? '').trim()) bits.push(normalizeSize(item.file_size_label));
    return bits;
  });
</script>

<article class="lrow">
  <a class="lrow-cover" class:adult-host={adultHidden} href={href} aria-hidden="true" tabindex="-1" title={displayTitle(item.title)}
     onclick={(event) => adultClickReveal(item.is_adult, item.cover, event)}>
    {#if coverOk}
      <img class:adult-blur={adultHidden} src={coverSrc} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async"
           onerror={nextCover} />
      {#if cardLabel}<span class="lrow-label" class:is-long={cardLabel.length > 4} dir="auto">{cardLabel}</span>{/if}
      {#if adultHidden}<span class="adult-badge">محتوای +۱۸</span>{/if}
      {#if item.is_paid && item.price_toman}<span class="paid-corner">پولی — {Number(item.price_toman).toLocaleString('en-US')} تومان</span>{/if}
    {:else}
      <span class="lrow-letter" aria-hidden="true">{initialFor(item.title)}</span>
    {/if}
    {#if hasRating}
      <span class="lrow-starplate" title={locale === 'en' ? `Rated ${Number(item.rating_avg ?? 0).toFixed(1)} of 5` : `امتیاز ${Number(item.rating_avg ?? 0).toFixed(1)} از ۵`}>
        <StarRating avg={Number(item.rating_avg ?? 0)} count={Number(item.rating_count ?? 0)}
                    size={15} variant="number" />
      </span>
    {/if}
  </a>

  <div class="lrow-main">
    <a class="lrow-title" href={href}>{displayTitle(item.title)}</a>
    <div class="lrow-meta">
      {#if kindText}<span class="ptile-kind"><KindWord kind={String(item.kind ?? '')} label={kindText} {locale} height={13} /></span>{/if}
      {#if item.is_paid && item.price_toman}<span class="paid-tag">پولی — {Number(item.price_toman).toLocaleString('en-US')} تومان</span>{/if}
      {#each metaBits as bit, i (i)}
        <span><bdi dir="auto">{bit}</bdi></span>
      {/each}
      <span>{locale === 'en' ? `${fa(Number(item.download_count ?? 0))} downloads` : `${fa(Number(item.download_count ?? 0))} دانلود`}</span>
    </div>
    <div class="lrow-actions">
      {#if dlHosted && onDownload}
        <button class="lrow-act primary" type="button" onclick={() => onDownload?.(item)}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/download.png" width="13" height="13" alt="" aria-hidden="true" />{locale === 'en' ? 'Download' : 'دانلود'}
        </button>
      {:else if dl}
        <a class="lrow-act primary" href={dl} target="_blank" rel="noopener noreferrer nofollow" onclick={() => onDownload?.(item)}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/download.png" width="13" height="13" alt="" aria-hidden="true" />{locale === 'en' ? 'Download' : 'دانلود'}
        </a>
      {/if}
      <a class="lrow-act" href={href}>{locale === 'en' ? 'Page' : 'صفحه'}</a>
      {#if onToggle && item.slug}
        <SaveButton active={savedOn} label={locale === 'en' ? `Save ${item.title} to library` : `ذخیره در کتابخانه: ${item.title}`}
                    onToggle={() => onToggle?.(item.slug as string)} disabled={!signedIn} />
      {:else if !signedIn}
        <SaveButton active={false} href="/auth" label={locale === 'en' ? 'Sign in to save' : 'برای ذخیره کردن وارد شو'} />
      {/if}
    </div>
  </div>
</article>

<style>
  .lrow-title{white-space:normal;overflow:visible;text-overflow:clip;overflow-wrap:anywhere;line-height:1.35}
  .lrow-label{position:absolute;inset:0;z-index:1;display:grid;place-items:center;padding:4px;pointer-events:none;background:linear-gradient(180deg,rgba(0,0,0,.25),rgba(0,0,0,.48));color:#fff;font-family:var(--face-title);font-weight:800;font-size:20px;line-height:1.2;text-align:center;text-shadow:0 1px 2px rgba(0,0,0,.65)}
  .lrow-label.is-long{font-size:11px}
</style>
