<script lang="ts">
  /**
   * The one place the rating star artwork lives (امتیاز ستاره‌ای).
   *
   * A rating is a number from 1 to 5, and the number is what the site shows: the average
   * as a Persian decimal («۴٫۲ از ۵ · ۱۲۳ رأی») next to the stars. The star shape is the
   * owner's pixel star `/assets/icons/pixel/star.png`, drawn as an <img> so it always
   * shows (no font glyph and no mask that can render empty) and follows the theme with
   * its on/off opacity.
   *
   * Two variants: `number` for cards and feed rows (one star + the average), `stars` for the
   * detail page header (five stars; clickable for a signed-in account, plus the sign-in hint
   * for a guest). 22 Dec (owner 21:11): the star and its number are bigger and clearer;
   * the minimum star size is 16px so old small call sites grow too.
   */
  import { onMount } from 'svelte';
  import { ratingCardLabel, ratingFilled, ratingLabel, ratingValue } from '$lib/rating';

  let {
    avg = 0,
    count = 0,
    my = 0,
    signedIn = false,
    variant = 'number',
    size = 14,
    onRate = null,
    busy = false
  }: {
    /** The listing's average, 0 when nobody has rated it. */
    avg?: number;
    /** How many ratings the average is made of. */
    count?: number;
    /** This account's own rating, 0 when it has not rated the listing. */
    my?: number;
    signedIn?: boolean;
    variant?: 'number' | 'stars';
    size?: number;
    onRate?: ((value: number) => void) | null;
    busy?: boolean;
  } = $props();

  // The mask artwork is tried first; onerror flips this and the SVG glyphs take over.
  let artworkOk = $state(true);
  let hover = $state(0);

  onMount(() => {
    const probe = new Image();
    probe.onerror = () => (artworkOk = false);
    probe.src = '/assets/rating-star.png';
  });

  /** Persian digits, one decimal: 4.25 reads ۴٫۳. */
  const num = (value: number, digits = 1) => ratingLabel(value, 'fa');
  const whole = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  /** The card shows the average as a plain latin number, the way the owner's mock does (4.2). */
  const fig = (value: number) => ratingCardLabel(value);

  let average = $derived(ratingValue(avg));
  let votes = $derived(Number(count || 0));
  let mine = $derived(Number(my || 0));
  /** The number variant never shrinks below 16px (owner 21:11: bigger, clearer star). */
  let starSize = $derived(variant === 'number' ? Math.max(16, Number(size) || 16) : Math.max(8, Number(size) || 14));
  /** Filled stars for the average; half stars are not drawn, the number carries precision. */
  let filled = $derived(ratingFilled(average));
  let shownFill = $derived(variant === 'stars' && hover ? hover : filled);

  const LABELS = ['۱ ستاره', '۲ ستاره', '۳ ستاره', '۴ ستاره', '۵ ستاره'];

  function star(fill: boolean) {
    return fill ? 'on' : 'off';
  }
</script>

{#snippet shape(fill: boolean)}
  <img loading="lazy" decoding="async" class="star-px {star(fill)}" src="/assets/icons/pixel/star.png"
       style={`--star-size:${starSize}px`} width={starSize} height={starSize} alt="" aria-hidden="true" />
{/snippet}

{#if variant === 'number'}
  <span class="rating-inline" style={`--star-size:${starSize}px`}
        title={votes > 0 ? `امتیاز ${num(average)} از ۵، از ${whole(votes)} رأی` : 'هنوز کسی امتیاز نداده'}>
    <img loading="lazy" decoding="async" class="star-px {average > 0 ? 'on' : 'off'}" src="/assets/icons/pixel/star.png"
         style={`--star-size:${starSize}px`} width={starSize} height={starSize} alt="" aria-hidden="true" />
    <b class="rating-number">{average > 0 ? fig(average) : '—'}</b>
  </span>
{:else}
  <div class="rating-block">
    <span class="rating-stars" role={onRate && signedIn ? 'group' : undefined}
          aria-label={onRate && signedIn ? 'به این مطلب امتیاز بده' : 'امتیاز این مطلب'}>
      {#if onRate && signedIn}
        {#each [1, 2, 3, 4, 5] as value (value)}
          <button type="button" class="star-hit" class:is-mine={value <= mine} disabled={busy}
                  aria-label={LABELS[value - 1]} aria-pressed={value === mine}
                  onmouseenter={() => (hover = value)} onmouseleave={() => (hover = 0)}
                  onfocus={() => (hover = value)} onblur={() => (hover = 0)}
                  onclick={() => onRate?.(value)}>
            {@render shape(value <= shownFill)}
          </button>
        {/each}
      {:else}
        {#each [1, 2, 3, 4, 5] as value (value)}
          {@render shape(value <= shownFill)}
        {/each}
      {/if}
    </span>

    {#if votes > 0}
      <span class="rating-text">{num(average)} از ۵ · {whole(votes)} رأی</span>
    {:else}
      <span class="rating-text muted">هنوز کسی امتیاز نداده</span>
    {/if}

    {#if signedIn && mine > 0}
      <span class="rating-mine">امتیاز تو: {whole(mine)} از ۵</span>
    {:else if signedIn}
      <span class="rating-mine muted">برای امتیاز دادن، ستاره‌ها رو بزن</span>
    {:else}
      <a class="rating-signin" href="/auth">برای امتیاز دادن وارد شو</a>
    {/if}
  </div>
{/if}

<style>
/* The rating star: the owner's pixel star from his icon set, drawn without smoothing
   so it always shows on every device (no font glyph, no CSS mask). */
.star-px{display:inline-block;width:var(--star-size,14px);height:var(--star-size,14px);flex:none;
  image-rendering:pixelated;object-fit:contain}
.star-px.off{opacity:.2}
.star-px.on{opacity:1}

/* card variant: the pixel star and the plain number, bigger and clearer */
.rating-inline{display:inline-flex;align-items:center;gap:6px;line-height:1;color:#fff}
.rating-inline .star-px{filter:drop-shadow(0 1px 1px rgba(0,0,0,.6))}
.rating-number{
  font-family:var(--face-display);font-weight:800;
  font-size:calc(var(--star-size,16px) * 1.25);letter-spacing:0;color:#fff;
  font-variant-numeric:tabular-nums;
}

/* detail variant: five stars, clickable when signed in */
.rating-block{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap}
.rating-stars{display:inline-flex;align-items:center;gap:2px;color:var(--ink)}
.rating-stars .star-px.off{opacity:.2}
.star-hit{
  display:grid;place-items:center;padding:4px;border:0;background:none;color:inherit;
  cursor:pointer;line-height:0;border-radius:0;min-width:26px;min-height:26px;
}
.star-hit:disabled{cursor:default;opacity:.6}
.star-hit:focus-visible{outline:2px solid var(--accent,var(--ink));outline-offset:2px}
.star-hit.is-mine{color:var(--ink)}
.rating-text{font-size:var(--fs-cap);color:var(--w-72);font-variant-numeric:tabular-nums}
.rating-mine{font-size:var(--fs-cap);color:var(--w-56)}
.muted{color:var(--w-56)}
.rating-signin{font-size:var(--fs-cap);color:var(--w-72);border-bottom:0}
.rating-signin:hover{color:var(--ink)}
</style>
