<script lang="ts">
  /**
   * The way back up on a long page.
   *
   * It appears once the visitor is a screen and a half down, sits at the inline-start edge
   * (the far side from the reading column in RTL), and is a plain anchor to #main so it works
   * before hydration. No layout moves when it appears: it is fixed and drawn over the page,
   * and the fade is 120ms. It is keyboard reachable and labelled in Persian.
   */
  import { ArrowUp } from 'lucide-svelte';
  import { page } from '$app/state';

  let shown = $state(false);

  $effect(() => {
    // The admin and account screens are forms, not long reading; keep them quiet.
    const quiet = ['/admin', '/account', '/auth', '/support'].some((prefix) => page.url.pathname.startsWith(prefix));
    const onScroll = () => (shown = !quiet && window.scrollY > 900);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  });

  function jump() {
    const reduce = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
  }
</script>

<!-- release 107: always mounted so it can fade and lift both ways; hidden state is
     pointer-events:none + visibility:hidden in app.css -->
<button class="to-top" class:is-shown={shown} type="button" onclick={jump}
        aria-label="برگرد بالا" title="برو بالا" aria-hidden={!shown} tabindex={shown ? 0 : -1}>
  <ArrowUp size={16} strokeWidth={1.8} aria-hidden="true" />
</button>
