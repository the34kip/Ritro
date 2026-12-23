<script lang="ts">
  /**
   * (d) Steam "Top Sellers" chart: kind tabs over a ranked list (rank, 2:3 thumb, title,
   * genre line, release date) and a preview panel for the row under the pointer (or the
   * first row). Where Steam prints a price, the row and the panel print the file size
   * (حجم) and download count, and the action is «دانلود». Free downloads, no prices.
   */
  import KindWord from '$lib/components/KindWord.svelte';
  import StarRating from '$lib/components/StarRating.svelte';
  import { initialFor } from '$lib/placeholders';
  import { listingPath } from '$lib/urls';
  import { displayTitle, normalizeSize } from '$lib/display';
  import { cardArt } from '$lib/cardArt';
  import type { FeedCard } from '$lib/api';
  import { adultBlurred } from '$lib/adult.svelte';

  let {
    title = '',
    eyebrow = '',
    items = [] as FeedCard[],
    locale = 'fa',
    limit = 10
  }: {
    title?: string;
    eyebrow?: string;
    items?: FeedCard[];
    locale?: 'fa' | 'en';
    limit?: number;
  } = $props();

  type Tab = { key: string; label: string };
  const TAB_DEFS = [
    { key: 'all', fa: 'همه', en: 'All' },
    { key: 'game', fa: 'بازی', en: 'Games' },
    { key: 'localization', fa: 'فارسی‌ساز', en: 'Localizations' },
    { key: 'mod', fa: 'مود', en: 'Mods' },
    { key: 'tool', fa: 'ابزار', en: 'Tools' }
  ];

  let pool = $derived(Array.isArray(items) ? items : []);
  let tab = $state('all');
  let active = $state(0);

  function kindGroup(card: FeedCard): string {
    const k = String(card.kind ?? '');
    if (k === 'featured') return 'game';
    return k;
  }
  let tabs = $derived<Tab[]>(
    TAB_DEFS
      .filter((t) => t.key === 'all' || pool.some((card) => kindGroup(card) === t.key))
      .map((t) => ({ key: t.key, label: locale === 'en' ? t.en : t.fa }))
  );
  const score = (card: FeedCard) =>
    Number(card.download_count ?? 0) * 2 + Number(card.view_count ?? 0) +
    Number(card.rating_avg ?? 0) * 20;
  let ranked = $derived.by(() => {
    const filtered = pool.filter((card) => tab === 'all' || kindGroup(card) === tab);
    return [...filtered].sort((a, b) => score(b) - score(a)).slice(0, limit);
  });
  let activeCard = $derived<FeedCard | null>(ranked[active] ?? ranked[0] ?? null);

  $effect(() => {
    if (active > ranked.length - 1) active = 0;
  });

  function pickTab(key: string) {
    tab = key;
    active = 0;
  }

  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  // The 16:9 preview panel uses the game's Steam hero; the 2:3 thumb keeps the cover.
  function wideImage(card: any): string {
    const aid = String(card?.steam_appid ?? '').replace(/\D/g, '');
    if (aid) return `https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/heroes/steam/${aid}.webp`;
    const a = cardArt(card, locale);
    return a.image || card.cover || '';
  }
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
  function dateOf(card: any): string {
    const raw = card?.published_at;
    if (!raw) return '';
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return '';
    try {
      return d.toLocaleDateString(locale === 'en' ? 'en-US' : 'fa-IR', { year: 'numeric', month: 'long', day: 'numeric' });
    } catch {
      return '';
    }
  }
</script>

{#if ranked.length}
  <section class="schart" aria-labelledby="schart-title">
    <header class="schart-head">
      <div class="schart-titles">
        {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
        <h2 id="schart-title">{title}</h2>
      </div>
      {#if tabs.length > 1}
        <div class="schart-tabs" role="tablist" aria-label={locale === 'en' ? 'Kinds' : 'نوع'}>
          {#each tabs as t (t.key)}
            <button type="button" class="schart-tab" class:is-active={tab === t.key}
                    role="tab" aria-selected={tab === t.key} onclick={() => pickTab(t.key)}>{t.label}</button>
          {/each}
        </div>
      {/if}
    </header>

    <div class="schart-body">
      <div class="schart-list">
        {#each ranked as card, index (card.slug ?? card.id ?? index)}
          {@const titleText = displayTitle(card.title)}
          {@const bits = tagsOf(card)}
          {@const date = dateOf(card)}
          <a class="schart-row" class:is-active={index === active}
             href={listingPath(card)} title={titleText}
             onmouseenter={() => (active = index)} onfocus={() => (active = index)}>
            <span class="schart-rank">{fa(index + 1)}</span>
            <span class="schart-thumb">
              {#if card.cover}
                <img src={card.cover} alt="" loading={index < 3 ? 'eager' : 'lazy'} decoding="async"
                     class:adult-blur={adultBlurred(card.is_adult, card.cover)} />
              {:else}
                <span class="swt-letter">{initialFor(card.title)}</span>
              {/if}
            </span>
            <span class="schart-info">
              <span class="schart-name" dir="auto">{titleText}</span>
              <span class="schart-line">
                {#if kindOf(card)}<span>{kindOf(card)}</span>{/if}
                {#each bits.slice(0, 2) as tag, i (i)}<i>·</i><span dir="auto">{tag}</span>{/each}
                {#if date}<i>·</i><span>{date}</span>{/if}
              </span>
              <span class="schart-line">
                {#if sizeOf(card)}<b><bdi dir="auto">{sizeOf(card)}</bdi></b>{/if}
                <span>{locale === 'en' ? `${fa(Number(card.download_count ?? 0))} downloads` : `${fa(Number(card.download_count ?? 0))} دانلود`}</span>
              </span>
            </span>
          </a>
        {/each}
      </div>

      {#if activeCard}
        {@const art = cardArt(activeCard, locale)}
        {@const image = wideImage(activeCard)}
        {@const activeTitle = displayTitle(activeCard.title)}
        {@const hasRating = Number(activeCard.rating_count ?? 0) > 0 && Number(activeCard.rating_avg ?? 0) > 0}
        <aside class="schart-preview" aria-live="polite">
          <a class="schart-preview-art" href={listingPath(activeCard)} title={activeTitle}>
            {#if image}
              <img class:adult-blur={adultBlurred(activeCard.is_adult, image)} src={image} alt="" loading="lazy" decoding="async" />
            {:else}
              <span class="swt-letter">{initialFor(activeCard.title)}</span>
            {/if}
            {#if art.overlay && art.label}<span class="swt-overlay" dir="auto">{art.label}</span>{/if}
          </a>
          <h3 class="schart-preview-title" dir="auto">{activeTitle}</h3>
          {#if hasRating}
            <div class="schart-preview-review">
              <StarRating avg={Number(activeCard.rating_avg ?? 0)} count={Number(activeCard.rating_count ?? 0)}
                          size={18} variant="number" />
              <span>{fa(Number(activeCard.rating_count ?? 0))} {locale === 'en' ? 'ratings' : 'رأی'}</span>
            </div>
          {/if}
          {#if tagsOf(activeCard).length}
            <div class="schart-preview-tags">
              {#each tagsOf(activeCard) as tag, i (i)}<i dir="auto">{tag}</i>{/each}
            </div>
          {/if}
          <div class="schart-preview-meta">
            {#if sizeOf(activeCard)}<span>{locale === 'en' ? 'Size' : 'حجم'}: <b><bdi dir="auto">{sizeOf(activeCard)}</bdi></b></span>{/if}
            <span>{locale === 'en' ? `${fa(Number(activeCard.download_count ?? 0))} downloads` : `${fa(Number(activeCard.download_count ?? 0))} دانلود`}</span>
          </div>
          <a class="schart-preview-cta" href={listingPath(activeCard)}>{locale === 'en' ? 'Download' : 'دانلود'}</a>
        </aside>
      {/if}
    </div>
  </section>
{/if}
