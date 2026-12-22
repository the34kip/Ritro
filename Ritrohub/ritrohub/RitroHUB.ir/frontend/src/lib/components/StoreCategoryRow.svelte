<script lang="ts">
  /**
   * (e) Steam "Browse by Category" row: 2:3 cover tiles with the genre name centred on a
   * dark pill, square scroll arrows at the edges, one count line under each tile.
   */
  let {
    title = '',
    eyebrow = '',
    items = [] as { label: string; count: number; image: string; href: string }[],
    locale = 'fa'
  }: {
    title?: string;
    eyebrow?: string;
    items?: { label: string; count: number; image: string; href: string }[];
    locale?: 'fa' | 'en';
  } = $props();

  let track: HTMLDivElement | undefined = $state();
  let list = $derived((Array.isArray(items) ? items : []).filter((item) => item && item.label));
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');

  function slide(direction: number) {
    if (!track) return;
    const step = Math.max(260, Math.round(track.clientWidth * 0.8));
    const rtl = typeof window !== 'undefined' && getComputedStyle(track).direction === 'rtl';
    track.scrollBy({ left: (rtl ? -1 : 1) * direction * step, behavior: 'smooth' });
  }
</script>

{#if list.length}
  <section class="scat" aria-labelledby="scat-title">
    <header class="scat-head">
      <div class="scat-titles">
        {#if eyebrow}<span class="eyebrow">{eyebrow}</span>{/if}
        <h2 id="scat-title">{title}</h2>
      </div>
      <a class="sbox-more" href="/tags">{locale === 'en' ? 'All categories' : 'همه دسته‌بندی‌ها'}</a>
    </header>
    <div class="scat-stage">
      <div class="scat-track" bind:this={track}>
        {#each list as item, index (item.label + index)}
          <a class="scat-tile" href={item.href} title={item.label}>
            <span class="scat-media">
              {#if item.image}<img src={item.image} alt="" loading="lazy" decoding="async" />{/if}
              <span class="scat-pill" dir="auto">{item.label}</span>
            </span>
            {#if item.count > 0}
              <span class="scat-count">{fa(item.count)} {locale === 'en' ? 'items' : 'مورد'}</span>
            {/if}
          </a>
        {/each}
      </div>
      {#if list.length > 4}
        <button class="sstore-arrow prev" type="button" onclick={() => slide(-1)}
                aria-label={locale === 'en' ? 'Previous categories' : 'دسته‌های قبلی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-right.png"
               width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </button>
        <button class="sstore-arrow next" type="button" onclick={() => slide(1)}
                aria-label={locale === 'en' ? 'Next categories' : 'دسته‌های بعدی'}>
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/chevron-left.png"
               width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />
        </button>
      {/if}
    </div>
  </section>
{/if}
