<script lang="ts">
  import '../app.css';
  import SiteHeader from '$lib/components/SiteHeader.svelte';
  import Dock from '$lib/components/Dock.svelte';
  import SiteFooter from '$lib/components/SiteFooter.svelte';
  import AdStrip from '$lib/components/AdStrip.svelte';
  import ToTop from '$lib/components/ToTop.svelte';
  import LoadingScreen from '$lib/components/LoadingScreen.svelte';
  import SiteBackground from '$lib/components/SiteBackground.svelte';
  import LauncherDownload from '$lib/components/LauncherDownload.svelte';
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
    lastPing = { path: pathname, at: now };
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
  // Release 107: a short fade + lift on <main> after each in-site navigation (the first
  // load is covered by the loading screen, so it is skipped). CSS does the animation.
  let mainEl = $state<HTMLElement | null>(null);
  afterNavigate(({ from }) => {
    if (!from || typeof window === 'undefined' || !mainEl) return;
    mainEl.classList.remove('page-enter');
    void mainEl.offsetWidth;
    mainEl.classList.add('page-enter');
  });
</script>

<LoadingScreen />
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
  <main id="main" tabindex="-1" bind:this={mainEl}>{@render children()}{#if page.url.pathname === '/'}<LauncherDownload {locale} />{/if}</main>
  <SiteFooter {content} locale={locale} {sources}/>
  <ToTop />
</div>
{/if}
