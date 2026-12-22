<script lang="ts">
  import '@fontsource/pixelify-sans/400.css';
  import '@fontsource/pixelify-sans/500.css';
  import '@fontsource/pixelify-sans/600.css';
  import '../app.css';
  import '../card-hover.css';
  import '../glass-dusk.css';
  import '../glass-dusk-2.css';
  import '../glass-dusk-3.css';
  import '../glass-dusk-4.css';
  import '../glass-dusk-5.css';
  import '../glass-dusk-6.css';
  import SiteHeader from '$lib/components/SiteHeader.svelte';
  import Dock from '$lib/components/Dock.svelte';
  import SiteFooter from '$lib/components/SiteFooter.svelte';
  import AdStrip from '$lib/components/AdStrip.svelte';
  import ToTop from '$lib/components/ToTop.svelte';
  import SiteBackground from '$lib/components/SiteBackground.svelte';
  import { page } from '$app/state';
  import { afterNavigate } from '$app/navigation';
  import { defaultSiteContent, resolveBackground, resolveAccent, accentInk, accentIconFilter, type SiteContent } from '$lib/api';
  import { registerServiceWorker } from '$lib/pwa';
  import { siteStore } from '$lib/siteStore.svelte';
  import { initAdultPref } from '$lib/adult.svelte';
  let { data, children } = $props();
  let content: SiteContent = $derived(data.siteContent ?? defaultSiteContent);
  let background = $derived(resolveBackground(content.appearance));
  // Release 80: the owner-set accent colour rides one CSS variable site-wide.
  // Release 108: default light grey #EAEAEA; the ink on accent fills is picked by contrast.
  let accent = $derived(resolveAccent(content.appearance));
  let accentInkColor = $derived(accentInk(accent));
  let accentStyle = $derived(`--accent:${accent};--accent-ink:${accentInkColor};--accent-icon-filter:${accentIconFilter(accentInkColor)}`);
  let bgSeed = $derived(Number(data.bgSeed) || 1);
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  // Admin and auth render their own frame (AdminShell / the sign-in card): no site header, footer or ad strip.
  let bare = $derived(page.url.pathname.startsWith('/admin') || page.url.pathname.startsWith('/auth'));
  // The homepage renders its own Ritro Bar with the same ads, so the global strip is skipped there.
  let showAdStrip = $derived(page.url.pathname !== '/' && !bare);
  let sources = $derived(data.sources ?? []);
  // Release 49 (speed): mirror the layout data into the client layout store once per change,
  // so in-site navigation reads the cached site content / sources instead of fetching them.
  $effect(() => {
    siteStore.apply({ siteContent: data.siteContent, sources: data.sources });
  });
  // Release 102: read the saved 18+ display choice once on the client (off by default).
  $effect(() => {
    initAdultPref();
  });
  // PWA: register the service worker in production, never on /admin or /auth (see $lib/pwa).
  $effect(() => {
    registerServiceWorker(page.url.pathname);
  });
  // Release 50: one anonymous visit ping per public page navigation, fire and forget.
  // Admin/auth pages never count; a hidden tab never counts; the API also drops bots,
  // admin/api/auth paths and repeats from one IP to the same path within 30 seconds.
  let lastPing = { path: '', at: 0 };
  afterNavigate(({ to }) => {
    if (typeof window === 'undefined' || typeof document === 'undefined') return;
    if (document.visibilityState === 'hidden') return;
    const pathname = to?.url?.pathname ?? page.url.pathname;
    if (!pathname || pathname.startsWith('/admin') || pathname.startsWith('/auth') || pathname.startsWith('/api')) return;
    const now = Date.now();
    if (lastPing.path === pathname && now - lastPing.at < 1500) return;
    lastPing.path = pathname;
    lastPing.at = now;
    const body = JSON.stringify({ path: pathname });
    try {
      if (navigator.sendBeacon) {
        navigator.sendBeacon('/api/visits/ping', new Blob([body], { type: 'application/json' }));
      } else {
        fetch('/api/visits/ping', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body,
          keepalive: true,
          credentials: 'omit'
        }).catch(() => {});
      }
    } catch { /* counting never disturbs a navigation */ }
  });
  // Glass Dusk cover accent: on a listing page the cover sets the accent. The image is
  // drawn into a 32x48 canvas, a hue histogram picks the strongest hue and --accent and
  // --tint are set on .site-shell. A grey cover, a tainted canvas or no cover keeps the
  // site accent (#EAEAEA fallback).
  function applyCoverAccent(pathname: string) {
    if (typeof window === 'undefined' || typeof document === 'undefined') return;
    const shell = document.querySelector<HTMLElement>('.site-shell');
    if (!shell) return;
    const reset = () => {
      shell.style.setProperty('--accent', accent);
      shell.style.setProperty('--accent-ink', accentInkColor);
      shell.style.setProperty('--accent-icon-filter', accentIconFilter(accentInkColor));
      shell.style.removeProperty('--tint');
    };
    const img = document.querySelector<HTMLImageElement>('.dl-page .dl-cover img') ?? document.querySelector<HTMLImageElement>('.dl-cover img');
    if (!pathname.startsWith('/downloads/') || !img) {
      reset();
      return;
    }
    const apply = () => {
      try {
        const canvas = document.createElement('canvas');
        canvas.width = 32;
        canvas.height = 48;
        const ctx = canvas.getContext('2d');
        if (!ctx) { reset(); return; }
        ctx.drawImage(img, 0, 0, 32, 48);
        const data = ctx.getImageData(0, 0, 32, 48).data;
        const bins = new Array<number>(36).fill(0);
        for (let i = 0; i < data.length; i += 4) {
          const r = data[i], g = data[i + 1], b = data[i + 2], a = data[i + 3];
          if (a < 128) continue;
          const max = Math.max(r, g, b), min = Math.min(r, g, b), chroma = max - min;
          if (max < 24 || chroma / max < 0.18) continue;
          let hue = 0;
          if (max === r) hue = (60 * ((g - b) / chroma) + 360) % 360;
          else if (max === g) hue = 60 * ((b - r) / chroma) + 120;
          else hue = 60 * ((r - g) / chroma) + 240;
          bins[Math.floor(hue / 10) % 36] += chroma / max;
        }
        let best = -1, bestScore = 0;
        for (let i = 0; i < 36; i += 1) {
          const score = bins[(i + 35) % 36] + bins[i] * 2 + bins[(i + 1) % 36];
          if (score > bestScore) { bestScore = score; best = i; }
        }
        if (best < 0 || bestScore <= 0) { reset(); return; }
        const hue = best * 10 + 5;
        const tint = `hsl(${hue} 62% 64%)`;
        shell.style.setProperty('--accent', tint);
        shell.style.setProperty('--accent-ink', '#0b0b0b');
        shell.style.setProperty('--accent-icon-filter', 'brightness(0)');
        shell.style.setProperty('--tint', tint);
      } catch { reset(); }
    };
    if (img.complete && img.naturalWidth) {
      apply();
    } else {
      reset();
      img.addEventListener('load', apply, { once: true });
      img.addEventListener('error', reset, { once: true });
    }
  }
  $effect(() => {
    const pathname = page.url.pathname;
    if (typeof window === 'undefined') return;
    const timer = window.setTimeout(() => applyCoverAccent(pathname), 90);
    return () => window.clearTimeout(timer);
  });
</script>

<!-- The head belongs to each page (see $lib/components/Seo.svelte): a brand title
     here as well would put two <title> tags in the document, and the browser shows the first. -->

{#if bare}
  <div class="bare-shell" style={accentStyle}>{@render children()}</div>
{:else}
<div class="site-shell" lang={locale} dir={locale === 'fa' ? 'rtl' : 'ltr'} data-locale={locale} style={accentStyle}>
  <SiteBackground preset={background.preset} image={background.image} opacity={background.opacity}
    pixelated={background.pixelated} seed={bgSeed} fixed />
  <a class="skip-link" href="#main">برو سر محتوای اصلی</a>
  <SiteHeader {content} currentUser={data.currentUser} locale={locale}/>
  <Dock currentUser={data.currentUser} {locale}/>
  {#if showAdStrip}<AdStrip ads={content.ads ?? []} donation={content.donation ?? defaultSiteContent.donation ?? null} {locale}/>{/if}
  <main id="main" tabindex="-1">{@render children()}</main>
  <SiteFooter {content} locale={locale} {sources}/>
  <ToTop />
</div>
{/if}
