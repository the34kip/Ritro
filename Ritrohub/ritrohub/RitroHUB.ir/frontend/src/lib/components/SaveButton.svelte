<script lang="ts">
  /**
   * Saving a listing to the library (کتابخانه).
   *
   * This is not a star and not a rating: the artwork is the owner's bookmark file
   * `/assets/save-bookmark.png`, drawn as a CSS mask over `currentColor` so it takes the
   * theme colour and the saved state instead of being a dark `<img>` on a dark page. If the
   * file cannot load, the pixel bookmark icon stands in, so the control is never broken.
   *
   * Two shapes: `icon` for cards, feed rows and the library grid, `pill` for the detail page
   * header, where the label is written out: «ذخیره کن» / «تو کتابخانه».
   */
  import { onMount } from 'svelte';

  let {
    active = false,
    label,
    text = '',
    href = '',
    onToggle = null,
    size = 15,
    disabled = false,
    variant = 'icon'
  }: {
    active?: boolean;
    /** Accessible name; always says what pressing it does. */
    label: string;
    /** The visible words, for the pill shape. */
    text?: string;
    href?: string;
    onToggle?: (() => void) | null;
    size?: number;
    disabled?: boolean;
    variant?: 'icon' | 'pill';
  } = $props();

  let artworkOk = $state(true);

  onMount(() => {
    const probe = new Image();
    probe.onerror = () => (artworkOk = false);
    probe.src = '/assets/save-bookmark.png';
  });
</script>

{#snippet art()}
  {#if artworkOk}
    <span class="save-shape" style={`--save-size:${size}px`} aria-hidden="true"></span>
  {:else}
    <img loading="lazy" decoding="async" class="px-icon" class:is-muted={!active} src="/assets/icons/pixel/bookmark.png" width={size} height={size} alt="" aria-hidden="true" style="image-rendering:pixelated" />
  {/if}
{/snippet}

{#if href}
  <a class="save" class:is-pill={variant === 'pill'} class:is-on={active} {href} aria-label={label}
     style={`--save-size:${size}px`}>
    {@render art()}{#if text}<span class="save-text">{text}</span>{/if}
  </a>
{:else}
  <button class="save" class:is-pill={variant === 'pill'} class:is-on={active} type="button"
          aria-pressed={active} aria-label={label} aria-disabled={disabled} {disabled}
          style={`--save-size:${size}px`} onclick={() => onToggle?.()}>
    {@render art()}{#if text}<span class="save-text">{text}</span>{/if}
  </button>
{/if}

<style>
/* The bookmark: one mask over currentColor. Unsaved it is white at 72% on a hairline;
   saved it is solid white on the off-white-tinted surface, and the pill says so in words. */
.save-shape{
  display:inline-block;width:var(--save-size,15px);height:var(--save-size,15px);flex:none;
  background-color:currentColor;
  -webkit-mask-image:url('/assets/save-bookmark.png');
  mask-image:url('/assets/save-bookmark.png');
  -webkit-mask-size:contain;mask-size:contain;
  -webkit-mask-repeat:no-repeat;mask-repeat:no-repeat;
  -webkit-mask-position:center;mask-position:center;
}
.save{
  display:inline-grid;place-items:center;padding:0;border:0;background:none;
  color:var(--w-72);line-height:1;cursor:pointer;border-radius:0;min-width:24px;min-height:24px;
}
.save:disabled{cursor:default;opacity:.5}
.save:hover{color:var(--accent,var(--ink))}
.save.is-pill{
  grid-auto-flow:column;gap:var(--s2);min-height:var(--tap);padding:0 var(--s4);
  border:0;border-radius:0;background:var(--surface-2);
  font-size:var(--fs-meta);color:var(--w-80);
}
.save.is-pill:hover{color:var(--ink);background:var(--surface-3)}
.save-text{white-space:nowrap}
.save.is-on{color:var(--ink)}
.save.is-pill.is-on{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-weight:700}
.save.is-pill.is-on:hover{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper))}
</style>
