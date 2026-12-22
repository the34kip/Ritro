<script lang="ts">
  /**
   * The owner's ad slots (release 75).
   *
   * Rules the owner locked for the site: square corners, no border, frame, hairline, shadow
   * or gradient; the block sits directly on the black page; a quiet «تبلیغ» / «تبلیغات» label
   * says what it is. Nothing renders when no ad is live, so a strip with no filled slot takes
   * no space at all.
   *
   * Several ads can be live at once (up to 8 in site-content). Each ad has a weight (1–100)
   * and an optional start/end window:
   * - only active + published ads with a picture or words, inside their window, take part;
   * - up to three slots are drawn at a time, picked by weighted random so a heavier ad shows
   *   more often; with more than three live ads the visible set rotates every 20 seconds;
   * - the first draw is plain order so the server-rendered HTML and the first client frame
   *   match; the rotation only starts in the browser;
   * - every image is lazy-loaded and decoded async: the ads never hold up the page.
   *
   * Phones (coarse pointer) keep the same 7:1 block in one sideways-snapped row, so an ad
   * never widens the page and never changes the layout around it.
   */
  type Ad = {
    image_url: string; url: string; title?: string; text?: string; order?: number;
    active: boolean; published?: boolean; weight?: number; starts_at?: string; ends_at?: string;
  };
  let {
    ads = [],
    donation: _donation = null,
    locale = 'fa',
    compact = false,
    embedded = false
  }: {
    ads?: Ad[];
    donation?: { url: string; label: string; enabled: boolean } | null;
    locale?: string;
    compact?: boolean;
    embedded?: boolean;
  } = $props();

  const MAX_SLOTS = 3;
  const ROTATE_MS = 20000;

  /** A date-only value (YYYY-MM-DD) runs its whole day in UTC; an ISO stamp keeps its zone. */
  function boundary(raw: unknown, endOfDay: boolean): number | null {
    const text = String(raw ?? '').trim();
    if (!text) return null;
    const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (dateOnly) {
      const [, y, m, d] = dateOnly;
      const stamp = Date.UTC(Number(y), Number(m) - 1, Number(d), endOfDay ? 23 : 0, endOfDay ? 59 : 0, endOfDay ? 59 : 0);
      return Number.isFinite(stamp) ? stamp : null;
    }
    const parsed = Date.parse(text);
    return Number.isFinite(parsed) ? parsed : null;
  }

  function isLive(ad: Ad, now: number): boolean {
    const start = boundary(ad.starts_at, false);
    const end = boundary(ad.ends_at, true);
    if (start !== null && now < start) return false;
    if (end !== null && now > end) return false;
    return true;
  }

  function weightOf(ad: Ad): number {
    const value = Number(ad.weight ?? 10);
    if (!Number.isFinite(value)) return 10;
    return Math.max(1, Math.min(100, Math.round(value)));
  }

  let pool = $derived(
    (ads ?? [])
      .map((ad, index) => ({ ...ad, _index: index }))
      .filter((ad) => ad.active && ad.published !== false
        && (String(ad.image_url ?? '').trim() || String(ad.title ?? '').trim() || String(ad.text ?? '').trim()))
      .sort((a, b) => Number(a.order ?? a._index) - Number(b.order ?? b._index))
  );

  // The time window is checked in the browser on each draw; on the server it is checked once.
  let drawn = $state<number[]>([]);

  /** Plain order for the first paint, then a weighted random draw among the live ads. */
  function draw(rotate: boolean): number[] {
    const now = Date.now();
    const live = pool.map((ad, index) => ({ ad, index })).filter((row) => isLive(row.ad, now));
    if (!rotate || live.length <= MAX_SLOTS) return live.slice(0, MAX_SLOTS).map((row) => row.index);
    const bag = live.map((row) => ({ ...row, w: weightOf(row.ad) }));
    const picked: number[] = [];
    while (picked.length < MAX_SLOTS && bag.length) {
      const total = bag.reduce((sum, row) => sum + row.w, 0);
      let roll = Math.random() * total;
      let at = 0;
      for (let i = 0; i < bag.length; i += 1) {
        roll -= bag[i].w;
        if (roll <= 0) { at = i; break; }
        at = i;
      }
      picked.push(bag[at].index);
      bag.splice(at, 1);
    }
    return picked;
  }

  $effect(() => {
    if (typeof window === 'undefined') return;
    // first client draw (weighted) and a rotation only while there is something to rotate
    drawn = draw(true);
    const hasRotation = pool.length > MAX_SLOTS;
    const timer = window.setInterval(() => {
      drawn = draw(true);
    }, hasRotation ? ROTATE_MS : 60000);
    return () => window.clearInterval(timer);
  });

  let visible = $derived(
    (drawn.length
      ? drawn.map((index) => pool.find((ad) => ad._index === index)).filter(Boolean)
      : pool.slice(0, MAX_SLOTS)) as (Ad & { _index: number })[]
  );
  let label = $derived(locale === 'en' ? 'Ad' : (visible.length > 1 ? 'تبلیغات' : 'تبلیغ'));
</script>

{#if visible.length}
  <aside class="ritro-promo" class:is-compact={compact} class:is-embedded={embedded} aria-label={locale === 'en' ? 'Ads' : 'تبلیغات'}>
    <span class="promo-label">{label}</span>
    <div class="promo-slots" style={`--slots:${Math.max(1, visible.length)}`}>
      {#each visible as ad, i (`${ad._index}-${ad.title ?? ad.image_url ?? ''}`)}
        {#if ad.url}
          <a class="promo-slot" href={ad.url} target="_blank" rel="sponsored nofollow noopener noreferrer"
             aria-label={ad.title || (locale === 'en' ? `Ad ${i + 1}` : `تبلیغ ${i + 1}`)}>
            {#if String(ad.image_url ?? '').trim()}
              <img src={ad.image_url} alt={ad.title || ''} loading="lazy" decoding="async" />
            {:else}
              <span class="promo-text">
                {#if ad.title}<strong>{ad.title}</strong>{/if}
                {#if ad.text}<small>{ad.text}</small>{/if}
              </span>
            {/if}
          </a>
        {:else}
          <div class="promo-slot" aria-label={ad.title || (locale === 'en' ? `Ad ${i + 1}` : `تبلیغ ${i + 1}`)}>
            {#if String(ad.image_url ?? '').trim()}
              <img src={ad.image_url} alt={ad.title || ''} loading="lazy" decoding="async" />
            {:else}
              <span class="promo-text">
                {#if ad.title}<strong>{ad.title}</strong>{/if}
                {#if ad.text}<small>{ad.text}</small>{/if}
              </span>
            {/if}
          </div>
        {/if}
      {/each}
    </div>
  </aside>
{/if}
<style>
/* Square-cornered blocks straight on the page: no border, no frame, no shadow, no radius.
   The image fills its 7:1 block; a text-only slot draws title + one line in the same shape.
   Nothing is drawn at all when no ad is live, so an empty slot never leaks into the page. */
.ritro-promo{width:100%;padding:var(--s2) var(--gutter) 0}
.promo-label{
  display:block;width:100%;max-width:var(--content);margin:0 auto 4px;
  font-family:var(--face-display);font-weight:700;font-size:var(--fs-cap);line-height:1.4;
  letter-spacing:.08em;color:var(--text);opacity:.6;
}
.promo-slots{
  width:100%;max-width:var(--content);margin:0 auto;
  display:grid;grid-template-columns:repeat(var(--slots,3),minmax(0,1fr));gap:var(--s2);
}
.promo-slot{
  display:grid;place-items:center;min-width:0;overflow:hidden;line-height:0;
  aspect-ratio:7/1;height:auto;background:var(--paper);border:0;border-radius:0;
  color:var(--text);text-decoration:none;
}
.promo-slot img{display:block;width:100%;height:100%;object-fit:cover;background:var(--paper)}
.promo-text{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:0 10px;text-align:center;line-height:1.4;min-width:0}
.promo-text strong{font-family:var(--face-display);font-size:var(--fs-cap);font-weight:700;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
.promo-text small{font-size:var(--fs-cap);color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
.promo-slot:hover .promo-text strong,.promo-slot:focus-visible .promo-text strong{color:var(--accent)}
.promo-slot:focus-visible{outline:2px solid var(--text);outline-offset:2px}
.ritro-promo.is-embedded{width:100%;padding:0 var(--gutter) var(--s2)}
.ritro-promo.is-compact{padding-bottom:var(--s2)}
.ritro-promo.is-compact .promo-slot{aspect-ratio:auto;height:clamp(40px,4.6vw,52px)}
.ritro-promo.is-compact .promo-slot img{object-fit:cover}
@media(max-width:700px){
  .promo-slots{gap:6px}
  .ritro-promo{padding-top:6px}
  .ritro-promo.is-compact .promo-slot{height:clamp(34px,8vw,44px)}
}
/* phones: one block at a time, swiped sideways; the row never widens the page */
@media (hover:none) and (pointer:coarse){
  .ritro-promo{padding:6px var(--gutter) 0}
  .ritro-promo.is-embedded{padding:0 var(--gutter) 6px}
  .promo-slots{
    display:flex;gap:8px;overflow-x:auto;scroll-snap-type:x mandatory;
    scrollbar-width:none;-webkit-overflow-scrolling:touch;overscroll-behavior-x:contain;
  }
  .promo-slots::-webkit-scrollbar{display:none}
  .promo-slot{flex:0 0 100%;min-width:0;scroll-snap-align:center;aspect-ratio:7/1;height:auto;min-height:0}
  .ritro-promo.is-compact .promo-slot{height:auto;aspect-ratio:7/1}
}
</style>
