<script lang="ts">
  /**
   * The site-wide background layer (release35).
   *
   * One component draws every preset the owner can pick in /admin/identity: the uploaded or
   * gallery image, six patterns drawn in pure CSS, and «نویز پیکسلی» — a 124×124 canvas of
   * seeded random soft-white pixels scaled up with image-rendering:pixelated. The seed comes
   * from the server through layout data, so every refresh draws a different pattern on both
   * the server-rendered page shell and the admin previews. No image files, no libraries.
   */
  import { browser } from '$app/environment';
  import { DEFAULT_BACKGROUND_IMAGE, type BackgroundPreset } from '$lib/api';

  let {
    preset = 'image',
    image = '',
    opacity = 40,
    pixelated = true,
    seed = 1,
    fixed = false
  }: {
    preset?: BackgroundPreset | string;
    image?: string;
    opacity?: number;
    pixelated?: boolean;
    seed?: number;
    fixed?: boolean;
  } = $props();

  const NOISE_SIZE = 124;
  const CSS_PRESETS = new Set(['checker', 'dots', 'scanlines', 'grid', 'glow']);
  // Release 49 (speed): one tile per seed, cached in sessionStorage so an in-site navigation
  // or a remount never repeats the 124×124 pixel loop. The key carries the seed, so a fresh
  // visit (new server seed) still gets its own pattern exactly as before.
  const NOISE_CACHE_PREFIX = 'ritro-noise-bg-';
  let drawnSeed = 0;

  let noiseTile = $state('');

  let alpha = $derived(Math.min(60, Math.max(0, Number(opacity) || 0)) / 100);
  let cleanPreset = $derived(
    ['plain', 'checker', 'dots', 'scanlines', 'grid', 'glow', 'image', 'noise'].includes(String(preset))
      ? (String(preset) as BackgroundPreset)
      : 'image'
  );
  /** Only a local asset path, a /data/uploads path or an http(s) URL ever reaches an <img>. */
  let safeImage = $derived.by(() => {
    const text = (image ?? '').trim();
    if (!text || /[\s"'()<>\\]/.test(text)) return '';
    if (text.startsWith('/assets/') || text.startsWith('/data/uploads/')) return text;
    if (/^https?:\/\//i.test(text)) return text;
    return '';
  });
  let imageSrc = $derived(cleanPreset === 'image' ? (safeImage || DEFAULT_BACKGROUND_IMAGE) : '');
  // T4: any query on the default tile (old ?v=6 or none) still counts as the tiled wall.
  let isDefaultTile = $derived.by(() => {
    const base = String(safeImage || '').split('?')[0];
    return !safeImage || base === '/assets/brand/bg-tile.jpg';
  });
  let patternClass = $derived(CSS_PRESETS.has(cleanPreset) ? cleanPreset : '');

  // Small deterministic PRNG (mulberry32): the same server seed always draws the same tile,
  // a new request draws a new one.
  function nextRandom(seedValue: number) {
    let state = (Math.floor(Math.abs(Number(seedValue) || 1)) % 4294967296) || 1;
    return () => {
      state = (state + 0x6d2b79f5) >>> 0;
      let t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  $effect(() => {
    if (!browser || cleanPreset !== 'noise') return;
    const seedValue = Number(seed) || 1;
    if (drawnSeed === seedValue && noiseTile) return;
    const cacheKey = `${NOISE_CACHE_PREFIX}${seedValue}`;
    try {
      const cached = sessionStorage.getItem(cacheKey);
      if (cached) {
        drawnSeed = seedValue;
        noiseTile = cached;
        return;
      }
    } catch { /* storage may be blocked */ }
    const random = nextRandom(seedValue);
    const canvas = document.createElement('canvas');
    canvas.width = NOISE_SIZE;
    canvas.height = NOISE_SIZE;
    const context = canvas.getContext('2d');
    if (!context) return;
    const pixels = context.createImageData(NOISE_SIZE, NOISE_SIZE);
    for (let index = 0; index < pixels.data.length; index += 4) {
      const roll = random();
      const bright = roll * roll * roll;
      pixels.data[index] = 242;
      pixels.data[index + 1] = 240;
      pixels.data[index + 2] = 234;
      pixels.data[index + 3] = Math.round(bright * 255);
    }
    context.putImageData(pixels, 0, 0);
    const tile = canvas.toDataURL('image/png');
    try { sessionStorage.setItem(cacheKey, tile); } catch { /* storage may be blocked */ }
    drawnSeed = seedValue;
    noiseTile = tile;
  });
</script>

<div class="site-bg" class:is-fixed={fixed} data-preset={cleanPreset} aria-hidden="true">
  {#if isDefaultTile}
    <div class="site-bg-layer site-bg-tile" style={`opacity:${alpha}`}></div>
  {:else if imageSrc}
    <img loading="lazy"
      class="site-bg-layer site-bg-img"
      class:is-pixelated={pixelated}
      src={imageSrc}
      alt=""
      decoding="async"
      style={`opacity:${alpha}`}
      onerror={(event) => { (event.currentTarget as HTMLImageElement).style.display = 'none'; }}
    />
  {:else if patternClass}
    <div class={`site-bg-layer site-bg-pattern p-${patternClass}`} style={`opacity:${alpha}`}></div>
  {:else if cleanPreset === 'noise' && noiseTile}
    <div class="site-bg-layer site-bg-noise" style={`opacity:${alpha};background-image:url(${noiseTile})`}></div>
  {/if}
</div>

<style>
  .site-bg-tile{background-image:url('/assets/brand/bg-tile.jpg?v=9');background-repeat:repeat;background-position:0 0;background-size:128px 128px;background-size:calc(100vh / 9) calc(100vh / 9)}
</style>
