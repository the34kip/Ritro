<script lang="ts">
  /**
   * Release 107: the listing kind («بازی»، «مود»، «فارسی‌ساز»، «ابزار»، «پیشنهادی») as a
   * pixel word. The site has no Persian pixel font, so each word is a small white-on-
   * transparent PNG under /assets/icons/pixel/words/ drawn from the display font and
   * thresholded on a coarse grid (16px tall), shown 1:1 with image-rendering:pixelated.
   * English pages, unknown kinds and a missing image fall back to the plain text label.
   */
  let {
    kind = '',
    label = '',
    locale = 'fa',
    height = 16
  }: {
    kind?: string;
    label?: string;
    locale?: 'fa' | 'en';
    height?: number;
  } = $props();

  const WORDS: Record<string, { src: string; fa: string }> = {
    game: { src: '/assets/icons/pixel/words/bazi.png', fa: 'بازی' },
    mod: { src: '/assets/icons/pixel/words/mod.png', fa: 'مود' },
    localization: { src: '/assets/icons/pixel/words/farsisaz.png', fa: 'فارسی‌ساز' },
    tool: { src: '/assets/icons/pixel/words/abzar.png', fa: 'ابزار' },
    featured: { src: '/assets/icons/pixel/words/pishnahadi.png', fa: 'پیشنهادی' }
  };

  let broken = $state(false);
  let word = $derived(locale === 'en' ? null : WORDS[kind] ?? null);
  let text = $derived(label.trim() || word?.fa || kind || '');
  let showImage = $derived(Boolean(word) && !broken);
</script>

{#if showImage && word}
  <img class="kind-word" src={word.src} alt={text} height={height}
       style={`height:${height}px`} loading="lazy" decoding="async"
       onerror={() => (broken = true)} />
{:else}
  <span class="kind-word-text">{text}</span>
{/if}

<style>
  .kind-word{display:inline-block;width:auto;max-width:100%;flex:none;vertical-align:middle;object-fit:contain;image-rendering:pixelated;image-rendering:crisp-edges}
  .kind-word-text{display:inline}
</style>
