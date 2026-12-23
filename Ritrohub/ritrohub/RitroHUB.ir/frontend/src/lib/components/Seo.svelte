<script lang="ts">
  /**
   * The head of one page, in one place: title, description, canonical, robots, Open Graph,
   * Twitter card, the fa-IR / x-default alternates, the Atom feed link, and the JSON-LD.
   *
   * Release 48: every page gets a complete, absolute share card. A listing passes its own
   * `/share/<id>.png` (1200×630); every other page falls back to the site card
   * `/share/site.png` — the same 1200×630 PNG drawn from the brand logo and background — so
   * og:image and twitter:image are always one absolute https address to a real image, with
   * its width and height beside it.
   *
   * The structured data is rendered with {@html}: it is a string built by `jsonLd()` in
   * $lib/seo, where every `<`, `>` and `&` is escaped, so a listing title can never close the
   * script tag. No client JavaScript runs for any of this.
   */
  import {
    DEFAULT_OG_IMAGE,
    DEFAULT_OG_IMAGE_SIZE,
    FEED_PATH,
    SITE_ORIGIN,
    abs,
    absAlternate,
    jsonLd
  } from '$lib/seo';

  let {
    title,
    description,
    path,
    image = '',
    imageSize = null,
    type = 'website',
    robots = '',
    jsonld = null,
    keywords = '',
    locale = 'fa'
  }: {
    /** The <title>: unique per page, written as a person would name the page. */
    title: string;
    description: string;
    /** The canonical path of this view (absolute URLs are accepted and used as they are). */
    path: string;
    image?: string;
    /** The picture's own size when it is known (a generated share card is 1200×630). */
    imageSize?: { width: number; height: number } | null;
    type?: 'website' | 'article';
    /** '' means indexable; ROBOTS_NOINDEX / ROBOTS_PRIVATE come from $lib/seo. */
    robots?: string;
    jsonld?: Record<string, any> | (Record<string, any> | null | undefined)[] | null;
    /** Release 102: Persian keywords for <meta name="keywords">; empty emits no tag. */
    keywords?: string;
    locale?: 'fa' | 'en';
  } = $props();

  let canonical = $derived(abs(path));
  // A page with no image of its own names the site card (/share/site.png, 1200×630).
  let hasOwnImage = $derived(Boolean(String(image ?? '').trim()));
  let ogImage = $derived(abs(hasOwnImage ? image : DEFAULT_OG_IMAGE));
  // The share cards are PNG; a listing may pass a .webp cover instead. The og:image:type
  // tag follows the real file, never a fixed mime.
  let ogImageType = $derived(/\.webp(?:\?|$)/i.test(ogImage) ? 'image/webp' : 'image/png');
  let knownSize = $derived(imageSize ?? (hasOwnImage ? null : DEFAULT_OG_IMAGE_SIZE));
  let structured = $derived(jsonLd(jsonld));
  // Release 102: the same URL serves Persian and English (?lang=en switches the shell), so
  // both hreflang entries point at the same canonical path; x-default stays Persian.
  let altFa = $derived(canonical);
  let altEn = $derived(absAlternate(toPath(canonical), 'en'));
  let safeTitle = $derived(String(title ?? '').replace(/\s+/g, ' ').trim());
  let safeDescription = $derived(String(description ?? '').replace(/\s+/g, ' ').trim());
  function toPath(url: string): string {
    return url.startsWith(SITE_ORIGIN) ? url.slice(SITE_ORIGIN.length) || '/' : url;
  }
</script>

<svelte:head>
  <title>{safeTitle}</title>
  <meta name="description" content={safeDescription} />
  {#if String(keywords ?? '').trim()}<meta name="keywords" content={String(keywords).trim()} />{/if}
  <link rel="canonical" href={canonical} />
  {#if robots}<meta name="robots" content={robots} />{/if}
  <link rel="alternate" hreflang="fa-IR" href={altFa} />
  <link rel="alternate" hreflang="en" href={altEn} />
  <link rel="alternate" hreflang="x-default" href={altFa} />
  <link rel="alternate" type="application/atom+xml" title="تازه‌های ریتروهاب" href={`${SITE_ORIGIN}${FEED_PATH}`} />
  <meta property="og:type" content={type} />
  <meta property="og:site_name" content="Ritrohub" />
  <meta property="og:locale" content={locale === 'en' ? 'en_US' : 'fa_IR'} />
  <meta property="og:locale:alternate" content={locale === 'en' ? 'fa_IR' : 'en_US'} />
  <meta property="og:title" content={safeTitle} />
  <meta property="og:description" content={safeDescription} />
  <meta property="og:url" content={canonical} />
  <meta property="og:image" content={ogImage} />
  <meta property="og:image:type" content={ogImageType} />
  <meta property="og:image:alt" content={safeTitle} />
  {#if knownSize}
    <meta property="og:image:width" content={String(knownSize.width)} />
    <meta property="og:image:height" content={String(knownSize.height)} />
  {/if}
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content={safeTitle} />
  <meta name="twitter:description" content={safeDescription} />
  <meta name="twitter:image" content={ogImage} />
  <meta name="twitter:image:alt" content={safeTitle} />
  {@html structured}
</svelte:head>
