<script lang="ts">
  /**
   * The loading screen: the pixel-dots animation over black, shown on first paint and
   * fading out once the page is ready. Pure CSS/VIDEO, no dependency.
   */
  import { onMount } from 'svelte';
  let hidden = $state(false);
  let gone = $state(false);
  onMount(() => {
    const done = () => {
      hidden = true;
      window.setTimeout(() => { gone = true; }, 320);
    };
    if (document.readyState === 'complete') {
      window.setTimeout(done, 260);
    } else {
      window.addEventListener('load', () => window.setTimeout(done, 200), { once: true });
      // never hold the page hostage if load is slow
      window.setTimeout(done, 600);
    }
  });
</script>

{#if !gone}
  <div class="load-screen" class:is-hidden={hidden} aria-hidden={hidden} role="status" aria-label="بارگذاری">
    <video class="load-video" src="/assets/loading/loading.mp4" poster="/assets/loading/loading-poster.jpg"
      autoplay muted loop playsinline preload="auto" disablepictureinpicture></video>
  </div>
{/if}


