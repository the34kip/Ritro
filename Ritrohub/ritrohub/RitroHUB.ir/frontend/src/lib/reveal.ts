/**
 * Release 107: scroll-reveal action for cards, rows and blocks below the fold.
 *
 * The CSS does all the work (`.reveal` / `.reveal.is-in` + `--reveal-delay`, transform and
 * opacity only). This action only watches the element with an IntersectionObserver and flips
 * the class once, the first time it comes into view.
 *
 * Deliberate choices:
 * - Elements already in the viewport at mount are left alone: no flash of content that was
 *   painted visible going back to invisible when the page hydrates.
 * - Reduced motion, no IntersectionObserver or SSR: nothing is hidden, the element simply
 *   stays visible.
 * - The delay is capped (60ms per card, at most 5 steps) so a row of twelve cards never
 *   feels slow, and no layout moves: only transform/opacity animate.
 */
export type RevealOptions = number | { delay?: number };

export function reveal(node: HTMLElement, options: RevealOptions = 0) {
  if (typeof window === 'undefined' || typeof IntersectionObserver === 'undefined') {
    return { destroy() {} };
  }
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return { destroy() {} };
  }
  const rawDelay = typeof options === 'number' ? options : Number(options?.delay ?? 0);
  const delay = Math.max(0, Math.min(400, Number.isFinite(rawDelay) ? rawDelay : 0));

  const rect = node.getBoundingClientRect();
  const vh = window.innerHeight || 800;
  const vw = window.innerWidth || 1200;
  const inView = rect.top < vh && rect.bottom > 0 && rect.left < vw && rect.right > 0;
  if (inView) return { destroy() {} };

  node.style.setProperty('--reveal-delay', `${delay}ms`);
  node.classList.add('reveal');

  const io = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add('is-in');
        io.unobserve(entry.target);
      }
    },
    { rootMargin: '60px 60px -6% 60px', threshold: 0.05 }
  );
  io.observe(node);

  return {
    destroy() {
      io.disconnect();
    }
  };
}
