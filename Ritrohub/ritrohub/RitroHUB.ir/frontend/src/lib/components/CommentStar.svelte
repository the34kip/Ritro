<script lang="ts">
  /**
   * The star on one comment (R1-lite21).
   *
   * The same monochrome artwork as the listing's rating (`/assets/rating-star.png` drawn as
   * a CSS mask over currentColor, 12–14px, no colour), with the count beside it. One account
   * has one star per comment, so the control is a toggle: `aria-pressed` says whether this
   * account starred it, and the parent owns the optimistic update and its rollback.
   *
   * The owner's pixel star is used, so the control never shows a broken image.
   */

  let {
    count = 0,
    active = false,
    disabled = false,
    size = 13,
    onToggle = null,
    label = ''
  }: {
    count?: number;
    active?: boolean;
    disabled?: boolean;
    size?: number;
    onToggle?: (() => void) | null;
    label?: string;
  } = $props();
</script>

{#snippet shape()}
  <img loading="lazy" decoding="async" class="comment-star-shape" class:is-on={active} src="/assets/icons/pixel/star.png"
       style={`--comment-star-size:${size}px`} width={size} height={size} alt="" aria-hidden="true" />
{/snippet}

<button type="button" class="comment-star" class:is-on={active} disabled={disabled}
        aria-pressed={active}
        aria-label={label || (active ? 'ستارهٔ خودت را از این نظر بردار' : 'به این نظر ستاره بده')}
        title={active ? 'ستارهٔ تو روی این نظر است' : 'به این نظر ستاره بده'}
        style={`--comment-star-size:${size}px`}
        onclick={() => onToggle?.()}>
  {@render shape()}
  <span class="comment-star-count">{Number(count || 0).toLocaleString('fa-IR')}</span>
</button>

<style>
  .comment-star{
    display:inline-flex;align-items:center;gap:4px;padding:3px 4px;margin:0;
    border:0;background:none;color:var(--ink);font:inherit;font-size:var(--fs-cap);line-height:1;
    cursor:pointer;border-radius:0;min-height:24px;
    font-variant-numeric:tabular-nums;
  }
  .comment-star:disabled{cursor:default;opacity:.55}
  .comment-star:focus-visible{outline:2px solid var(--w-24);outline-offset:1px}
  .comment-star-shape{
    display:inline-block;width:var(--comment-star-size,13px);height:var(--comment-star-size,13px);flex:none;
    image-rendering:pixelated;object-fit:contain;
    opacity:.24;transition:opacity .14s ease;
  }
  .comment-star-shape.is-on{opacity:1}
  .comment-star-count{color:var(--w-56)}
  .comment-star.is-on .comment-star-count{color:var(--w-80)}
</style>
