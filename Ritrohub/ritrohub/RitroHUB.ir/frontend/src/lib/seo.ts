/**
 * The one place that holds what search engines read.
 *
 * Everything here is built from data the page already loaded: no request of its own, no
 * client JavaScript, nothing invented. A value the site does not know is left out instead of
 * guessed (an empty `aggregateRating` is worse than none: Google reports it as an error).
 *
 * Three jobs:
 *   1. the origin, the language and the brand strings that go into absolute URLs;
 *   2. the schema.org builders — WebSite, Organization, Breadcrumb, ItemList, CollectionPage,
 *      VideoGame / SoftwareApplication, Article, AboutPage;
 *   3. `jsonLd()` — one `<script type="application/ld+json">` built with JSON.stringify and
 *      serialized with every `<`, `>` and `&` escaped, so a listing title can never break out
 *      of the script tag, and `svelte:head` renders it with `{@html ...}`.
 */

export const SITE_ORIGIN = 'https://ritrohub.ir';
export const SITE_LANG = 'fa-IR';
export const BRAND_FA = 'ریتروهاب';
export const BRAND_LATIN = 'Ritrohub';
export const BRAND_LOGO = '/assets/brand/website/ritrohub-tile-512.webp?v=4';
/**
 * Every page that is not a listing points its og:image at the site share card:
 * `/share/site.png`, one 1200×630 PNG drawn on the server from the brand logo and the site
 * background (release 48). It is always a real PNG on this origin, never a 1024 square.
 */
export const DEFAULT_OG_IMAGE = '/share/site.webp';
/** The clean vector-derived square mark (JSON-LD logo) and the site card's own size. */
export const BRAND_LOGO_SIZE = { width: 512, height: 512 };
export const DEFAULT_OG_IMAGE_SIZE = { width: 1200, height: 630 };
export const FEED_PATH = '/feed.xml';

export const ROBOTS_NOINDEX = 'noindex,follow';
export const ROBOTS_PRIVATE = 'noindex,nofollow';

type Ld = Record<string, any>;

/** An absolute URL for a path, a stored address or an API-relative image path. */
export function abs(path: string): string {
  const value = String(path ?? '').trim();
  if (!value) return `${SITE_ORIGIN}/`;
  if (/^https?:\/\//i.test(value)) return value;
  return `${SITE_ORIGIN}${value.startsWith('/') ? '' : '/'}${value}`;
}

/** The same canonical address in another language (`?lang=en`), for the hreflang pair. */
export function absAlternate(path: string, lang: 'fa' | 'en'): string {
  const base = abs(path);
  if (lang === 'fa') return base;
  const [head, frag] = base.split('#');
  const sep = head.includes('?') ? '&' : '?';
  return `${head}${sep}lang=en${frag ? `#${frag}` : ''}`;
}

/** One line of plain text, cut at a word boundary: what a meta description needs. */
export function plainText(value: unknown, max = 300): string {
  const text = String(value ?? '').replace(/\s+/g, ' ').trim();
  if (text.length <= max) return text;
  const cut = text.slice(0, max);
  const space = cut.lastIndexOf(' ');
  return `${(space > max * 0.6 ? cut.slice(0, space) : cut).trim()}…`;
}

/** Nothing worth emitting: an empty string, null, an empty array or an empty object. */
function isEmpty(value: unknown): boolean {
  if (value === null || value === undefined || value === '') return true;
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === 'object') return Object.keys(value as object).length === 0;
  return false;
}

/** Drop every empty branch, deepest first, so no stray key or empty object is emitted. */
function clean<T>(value: T): T {
  if (Array.isArray(value)) {
    return value.map((item) => clean(item)).filter((item) => !isEmpty(item)) as T;
  }
  if (value && typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      const next = clean(item);
      if (!isEmpty(next)) out[key] = next;
    }
    return out as T;
  }
  return value;
}

function jsonString(value: unknown): string {
  return JSON.stringify(value)
    .replace(/</g, '\\u003c')
    .replace(/>/g, '\\u003e')
    .replace(/&/g, '\\u0026')
    .replace(/\u2028/g, '\\u2028')
    .replace(/\u2029/g, '\\u2029');
}

/** The `<script type="application/ld+json">` for one object, or one `@graph` of several. */
export function jsonLd(input: Ld | (Ld | null | undefined)[] | null | undefined): string {
  const items = (Array.isArray(input) ? input : [input]).filter(
    (item): item is Ld => Boolean(item) && Object.keys(item as Ld).length > 0
  );
  if (!items.length) return '';
  const payload =
    items.length === 1
      ? { '@context': 'https://schema.org', ...items[0] }
      : { '@context': 'https://schema.org', '@graph': items };
  return `<script type="application/ld+json">${jsonString(clean(payload))}</script>`;
}

/* ------------------------------------------------------------------ site-wide */

export type BrandFacts = {
  name?: string;
  tagline?: string;
  description?: string;
  logo?: string;
  /** Public profiles of the brand. Empty unless the site content really holds one. */
  sameAs?: string[];
  /** The address a person writes to. Empty unless the owner set one. */
  email?: string;
};

export function webSiteLd(): Ld {
  return {
    '@type': 'WebSite',
    '@id': `${SITE_ORIGIN}/#website`,
    name: BRAND_FA,
    alternateName: BRAND_LATIN,
    url: `${SITE_ORIGIN}/`,
    inLanguage: SITE_LANG,
    publisher: { '@id': `${SITE_ORIGIN}/#organization` },
    potentialAction: {
      '@type': 'SearchAction',
      target: {
        '@type': 'EntryPoint',
        urlTemplate: `${SITE_ORIGIN}/downloads?q={search_term_string}`
      },
      'query-input': 'required name=search_term_string'
    }
  };
}

/**
 * The brand as an entity. `sameAs` and `email` are drawn only from the site content's
 * ``links`` fields: the owner's Telegram channel and contact address. When those are empty the
 * keys are left out, because a made-up profile link would be a lie, not a boost.
 */
export function organizationLd(brand: BrandFacts = {}): Ld {
  const sameAs = (brand.sameAs ?? []).map((url) => url.trim()).filter(Boolean);
  const email = (brand.email ?? '').trim();
  return {
    '@type': 'Organization',
    '@id': `${SITE_ORIGIN}/#organization`,
    name: brand.name?.trim() || BRAND_LATIN,
    alternateName: BRAND_FA,
    url: `${SITE_ORIGIN}/`,
    logo: {
      '@type': 'ImageObject',
      url: abs(brand.logo?.trim() || BRAND_LOGO),
      ...BRAND_LOGO_SIZE
    },
    description: plainText(brand.description || brand.tagline || '', 300),
    knowsAbout: ['بازی ویدئویی', 'مود', 'فارسی سازی بازی', 'دانلود بازی'],
    ...(sameAs.length ? { sameAs } : {}),
    ...(email ? { email } : {})
  };
}

/** خانه › دانلود ها › … — the same trail the page's own back-links follow. */
export function breadcrumbLd(items: { name: string; path: string }[]): Ld {
  const trail = [{ name: 'خانه', path: '/' }, ...items];
  return {
    '@type': 'BreadcrumbList',
    '@id': `${abs(trail[trail.length - 1].path)}#breadcrumb`,
    itemListElement: trail.map((item, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name: item.name,
      item: abs(item.path)
    }))
  };
}

/* ------------------------------------------------------------------- listings */

export type ListingFacts = {
  slug: string;
  /** The canonical address the API builds (/<title-slug>/<Kind>/<id>); the slug is the fallback. */
  url?: string;
  title: string;
  kind?: string;
  kind_label?: string;
  summary?: string;
  description?: string;
  body?: string;
  images?: string[];
  cover?: string;
  version?: string;
  latest_version?: string;
  publisher?: string;
  contributor_name?: string;
  source_site_name?: string;
  sources?: { name?: string; url?: string; logo?: string }[];
  companies?: { name?: string; logo?: string }[];
  download_parts?: { label?: string; url?: string }[];
  first_part_url?: string;
  rating_avg?: number;
  rating_count?: number;
  published_at?: string | null;
  last_update_at?: string | null;
  /** Release 102: the Persian keywords and FAQ/HowTo facts the page already carries. */
  tags?: string[];
  aliases?: string[];
  related_game?: { title?: string; slug?: string; url?: string } | null;
  company?: { name?: string; slug?: string } | null;
  file_size_label?: string;
  requirements_min?: string;
  requirements_recommended?: string;
};

function listingImages(listing: ListingFacts): string[] {
  const raw = [listing.cover, ...(listing.images ?? [])].filter(Boolean) as string[];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const item of raw) {
    const url = abs(item);
    if (!seen.has(url)) {
      seen.add(url);
      out.push(url);
    }
  }
  return out;
}

/** Only what the votes actually say: no votes, no rating block. */
function aggregateRating(listing: ListingFacts): Ld | null {
  const count = Math.max(0, Math.trunc(Number(listing.rating_count ?? 0)));
  const average = Number(listing.rating_avg ?? 0);
  if (!count || !(average > 0)) return null;
  return {
    '@type': 'AggregateRating',
    ratingValue: Math.min(5, Math.max(1, Math.round(average * 100) / 100)),
    ratingCount: count,
    bestRating: 5,
    worstRating: 1
  };
}

const PART_URL = /^https?:\/\/[^\s]+$/i;

function firstDownloadUrl(listing: ListingFacts): string {
  const parts = listing.download_parts ?? [];
  for (const part of parts) {
    const url = String(part?.url ?? '').trim();
    if (PART_URL.test(url)) return url;
  }
  const first = String(listing.first_part_url ?? '').trim();
  return PART_URL.test(first) ? first : '';
}

function commonListingFacts(listing: ListingFacts): Ld {
  const images = listingImages(listing);
  const company = (listing.companies ?? [])[0] ?? null;
  const companyName = String(company?.name ?? '').trim();
  const contributor = String(listing.contributor_name ?? '').trim();
  // The name the page itself prints: the company when there is one, else the typed
  // publisher line, else the source site the file came from. Never invented.
  const sourceName = String(listing.source_site_name ?? '').trim()
    || String((listing.sources ?? []).map((row) => String(row?.name ?? '').trim()).find(Boolean) ?? '');
  const namedBy = companyName || String(listing.publisher ?? '').trim() || sourceName;
  const organisation = namedBy
    ? {
        '@type': 'Organization',
        name: namedBy,
        logo: company?.logo ? abs(String(company.logo)) : ''
      }
    : null;
  const canonical = String(listing.url ?? '').trim();
  const url = canonical
    ? abs(canonical)
    : `${SITE_ORIGIN}/downloads/${encodeURIComponent(listing.slug)}`;
  const tags = (listing.tags ?? []).map((tag) => String(tag ?? '').trim()).filter(Boolean);
  const aliases = [...new Set([...(listing.aliases ?? []), ...tags])].map((v) => String(v ?? '').trim()).filter(Boolean);
  return {
    '@id': `${url}#listing`,
    name: String(listing.title ?? '').trim(),
    alternateName: aliases.length ? aliases : '',
    description: plainText(listing.summary || listing.description || listing.body || '', 400),
    keywords: listingKeywords(listing),
    url,
    inLanguage: SITE_LANG,
    image: images,
    screenshot: images.slice(1),
    operatingSystem: 'Windows',
    softwareVersion: String(listing.version ?? listing.latest_version ?? '').trim(),
    datePublished: listing.published_at || '',
    dateModified: listing.last_update_at || listing.published_at || '',
    isAccessibleForFree: true,
    publisher: organisation,
    author: contributor
      ? { '@type': 'Person', name: contributor }
      : (namedBy ? { '@type': 'Organization', name: namedBy } : null),
    offers: {
      '@type': 'Offer',
      price: 0,
      priceCurrency: 'IRR',
      url,
      availability: 'https://schema.org/InStock'
    },
    downloadUrl: firstDownloadUrl(listing),
    aggregateRating: aggregateRating(listing)
  };
}

/** The markup of one listing page: a game is a VideoGame, everything else an application. */
export function listingLd(listing: ListingFacts): Ld {
  const facts = commonListingFacts(listing);
  const tags = (listing.tags ?? []).map((tag) => String(tag ?? '').trim()).filter(Boolean);
  const requirements = plainText(
    [listing.requirements_min, listing.requirements_recommended].filter(Boolean).join(' \n '), 400
  );
  if (listing.kind === 'game' || listing.kind === 'featured') {
    return {
      '@type': 'VideoGame',
      ...facts,
      applicationCategory: 'GameApplication',
      gamePlatform: ['PC', 'Windows'],
      ...(tags.length ? { genre: tags } : {}),
      ...(requirements ? { softwareRequirements: requirements } : {})
    };
  }
  return {
    '@type': 'SoftwareApplication',
    ...facts,
    applicationCategory: listing.kind === 'featured' ? 'GameApplication' : 'UtilitiesApplication',
    ...(tags.length ? { genre: tags } : {}),
    ...(requirements ? { softwareRequirements: requirements } : {})
  };
}

/* ------------------------------------------------ release 102: listing copy + FAQ */

/** «دانلود بازی / ماد / فارسی ساز / ابزار» — the phrase Persian searches actually type. */
export function listingKindPhrase(kind?: string): string {
  switch (String(kind ?? '')) {
    case 'game': return 'دانلود بازی';
    case 'featured': return 'دانلود بازی ویژه';
    case 'mod': return 'دانلود ماد';
    case 'localization': return 'دانلود فارسی ساز';
    case 'tool': return 'دانلود ابزار';
    default: return 'دانلود';
  }
}

function listingVersion(listing: ListingFacts): string {
  return String(listing.version ?? listing.latest_version ?? '').trim();
}

/** The <title> of a listing: the search phrase first, the real facts, then the brand. */
export function listingHeadTitle(listing: ListingFacts): string {
  const title = String(listing.title ?? '').trim();
  const kind = String(listing.kind ?? '');
  const phrase = listingKindPhrase(kind);
  const version = listingVersion(listing);
  const related = String(listing.related_game?.title ?? '').trim();
  const tags = (listing.tags ?? []).map((tag) => String(tag ?? '').trim()).filter(Boolean).slice(0, 2);
  const parts: string[] = [`${phrase} ${title}`];
  if (kind === 'game' || kind === 'featured') parts.push(version ? `نسخه کامپیوتر ${version}` : 'نسخه کامپیوتر');
  else if (version) parts.push(version);
  if ((kind === 'mod' || kind === 'localization') && related) parts.push(`برای ${related}`);
  if (tags.length) parts.push(tags.join('، '));
  return `${parts.join(' ')} | ${BRAND_FA}`.replace(/\s+/g, ' ').trim();
}

/** The <meta description> of a listing: the phrase, the facts, then the listing's own words. */
export function listingHeadDescription(listing: ListingFacts): string {
  const title = String(listing.title ?? '').trim();
  const kind = String(listing.kind ?? '');
  const phrase = listingKindPhrase(kind);
  const version = listingVersion(listing);
  const size = String(listing.file_size_label ?? '').trim();
  const tags = (listing.tags ?? []).map((tag) => String(tag ?? '').trim()).filter(Boolean).slice(0, 5);
  const related = String(listing.related_game?.title ?? '').trim();
  const head: string[] = [`${phrase} ${title}`];
  if (kind === 'game' || kind === 'featured') head.push(version ? `نسخه کامپیوتر ${version}` : 'نسخه کامپیوتر');
  else if (version) head.push(`نسخه ${version}`);
  if ((kind === 'mod' || kind === 'localization') && related) head.push(`برای بازی ${related}`);
  if (size) head.push(`حجم ${size}`);
  let intro = head.join('، ');
  if (tags.length) intro += ` — ${tags.join('، ')}`;
  const body = String(listing.summary || listing.description || listing.body || '').trim();
  return plainText(body ? `${intro}. ${body}` : `${intro}؛ دانلود مستقیم از ${BRAND_FA}.`, 200);
}

/** The Persian keyword line for <meta name="keywords"> and the JSON-LD keywords field. */
export function listingKeywords(listing: ListingFacts): string {
  const title = String(listing.title ?? '').trim();
  const kind = String(listing.kind ?? '');
  const phrase = listingKindPhrase(kind);
  const tags = (listing.tags ?? []).map((tag) => String(tag ?? '').trim()).filter(Boolean);
  const related = String(listing.related_game?.title ?? '').trim();
  const company = String(listing.company?.name ?? listing.publisher ?? '').trim();
  const aliases = (listing.aliases ?? []).map((v) => String(v ?? '').trim()).filter(Boolean);
  const out: string[] = [
    `${phrase} ${title}`,
    title,
    ...tags,
    ...aliases,
    ...(related ? [`${phrase} ${title} برای ${related}`, `ماد ${related}`, `فارسی ساز ${related}`] : []),
    ...(company ? [company] : []),
    ...(kind === 'game' || kind === 'featured' ? ['نسخه کامپیوتر', 'دانلود بازی کامپیوتر'] : []),
    'دانلود مستقیم',
    BRAND_FA
  ];
  return [...new Set(out.filter(Boolean))].slice(0, 24).join('، ');
}

/** The download parts a listing really has (its own plus every edition). */
function listingPartCount(listing: ListingFacts): number {
  const own = (listing.download_parts ?? []).length;
  const editions = (listing as any).editions;
  const extra = Array.isArray(editions)
    ? editions.reduce((sum: number, row: any) => sum + ((row?.download_parts ?? []).length || 0), 0)
    : 0;
  return own + extra + (String(listing.first_part_url ?? '').trim() ? 1 : 0);
}

/**
 * FAQPage markup built only from the listing's own facts (nothing invented): what the item
 * is, how its download works on this site, its system requirements when they are recorded,
 * and the archive password note when one is stored (the password itself is never repeated
 * in the markup, only where to find it).
 */
export function listingFaqLd(listing: ListingFacts): Ld | null {
  const title = String(listing.title ?? '').trim();
  const kind = listingKindPhrase(listing.kind);
  const version = listingVersion(listing);
  const size = String(listing.file_size_label ?? '').trim();
  const summary = String(listing.summary || listing.description || '').trim();
  const parts = listingPartCount(listing);
  const items: { question: string; answer: string }[] = [];
  if (summary) {
    items.push({
      question: `${title} چیست؟`,
      answer: plainText(`${kind} ${title}${version ? `، نسخه ${version}` : ''}${size ? `، حجم ${size}` : ''}. ${summary}`, 300)
    });
  }
  if (parts > 0) {
    items.push({
      question: `چطور ${title} را دانلود کنم؟`,
      answer: plainText(
        `به بخش «لینک های دانلود» صفحه بروید؛ برای شروع دانلود وارد حساب کاربری شوید و دکمهٔ دانلود ${version ? `نسخه ${version}` : 'همان نسخه'} را بزنید. لینک ها در همین صفحه اند${size ? ` و حجم فایل ${size} است` : ''}.`,
        300
      )
    });
  }
  const reqMin = String(listing.requirements_min ?? '').trim();
  const reqRec = String(listing.requirements_recommended ?? '').trim();
  if (reqMin || reqRec) {
    items.push({
      question: `سیستم مورد نیاز ${title} چیست؟`,
      answer: plainText(
        [reqMin ? `حداقل: ${reqMin}` : '', reqRec ? `پیشنهادی: ${reqRec}` : ''].filter(Boolean).join(' — '),
        400
      )
    });
  }
  if (String((listing as any).archive_password ?? '').trim()) {
    items.push({
      question: `رمز فایل فشردهٔ ${title} چیست؟`,
      answer: 'رمز فایل فشرده کنار لینک های دانلود همین صفحه نوشته شده و با دکمهٔ «کپی رمز» کپی می شود.'
    });
  }
  if (!items.length) return null;
  return {
    '@type': 'FAQPage',
    '@id': `${commonListingFacts(listing).url}#faq`,
    inLanguage: SITE_LANG,
    mainEntity: items.map((item) => ({
      '@type': 'Question',
      name: item.question,
      acceptedAnswer: { '@type': 'Answer', text: item.answer }
    }))
  };
}

/**
 * HowTo markup for the download steps the page really offers: open the page, pick an
 * edition when there is more than one, press download (signed in), and enter the archive
 * password when one is stored. Only emitted when the listing has at least one part.
 */
export function listingHowToLd(listing: ListingFacts): Ld | null {
  if (listingPartCount(listing) <= 0) return null;
  const title = String(listing.title ?? '').trim();
  const version = listingVersion(listing);
  const editions = Array.isArray((listing as any).editions) ? (listing as any).editions : [];
  const platforms = Array.isArray((listing as any).platforms) ? (listing as any).platforms : [];
  const steps: { name: string; text: string }[] = [];
  steps.push({
    name: 'باز کردن صفحه',
    text: `صفحهٔ ${title} را باز کنید و بخش «لینک های دانلود» را ببینید.`
  });
  if (editions.length > 1 || platforms.length > 1) {
    steps.push({
      name: 'انتخاب نسخه',
      text: 'نسخه یا پلتفرم مورد نظر (مثلاً کامپیوتر) را از فهرست نسخه ها انتخاب کنید.'
    });
  }
  steps.push({
    name: 'شروع دانلود',
    text: `وارد حساب کاربری شوید و دکمهٔ دانلود${version ? ` نسخه ${version}` : ''} را بزنید تا فایل باز شود.`
  });
  if (String((listing as any).archive_password ?? '').trim()) {
    steps.push({
      name: 'باز کردن فایل فشرده',
      text: 'رمز فایل فشرده کنار لینک دانلود در همین صفحه است؛ آن را کپی و هنگام استخراج وارد کنید.'
    });
  }
  return {
    '@type': 'HowTo',
    '@id': `${commonListingFacts(listing).url}#howto`,
    name: `نحوهٔ دانلود ${title}`,
    inLanguage: SITE_LANG,
    step: steps.map((step, index) => ({
      '@type': 'HowToStep',
      position: index + 1,
      name: step.name,
      text: step.text
    }))
  };
}

/** The patch feed of a listing as an ItemList of Articles: no page of its own per entry. */
export function patchListLd(
  entries: { version?: string; title?: string; body?: string; shown_at?: string | null; released_at?: string | null }[],
  opts: { name: string; listing_url: string }
): Ld | null {
  if (!entries.length) return null;
  return {
    '@type': 'ItemList',
    name: opts.name,
    numberOfItems: entries.length,
    itemListElement: entries.map((entry, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      item: {
        '@type': 'Article',
        headline: [entry.version, entry.title].filter(Boolean).join(' — ').trim() || 'تغییر',
        datePublished: entry.released_at || entry.shown_at || '',
        articleBody: String(entry.body ?? '').length <= 400 ? plainText(entry.body, 400) : '',
        isPartOf: `${opts.listing_url}#updates`,
        inLanguage: SITE_LANG
      }
    }))
  };
}

/* ------------------------------------------------------------------ collections */

export type ItemFacts = { name: string; path: string; image?: string };

export function itemListLd(items: ItemFacts[], opts: { name?: string; url?: string } = {}): Ld | null {
  const rows = items.filter((item) => item && item.path && item.name);
  if (!rows.length) return null;
  return {
    '@type': 'ItemList',
    name: opts.name || '',
    url: opts.url ? abs(opts.url) : '',
    numberOfItems: rows.length,
    itemListElement: rows.map((item, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name: plainText(item.name, 200),
      url: abs(item.path),
      image: item.image ? abs(item.image) : ''
    }))
  };
}

/** A page that is a list of things: about itself, plus the list, plus its breadcrumb. */
export function collectionPageLd(opts: {
  name: string;
  description: string;
  path: string;
  items: ItemFacts[];
  breadcrumb?: { name: string; path: string }[];
}): Ld {
  const url = abs(opts.path);
  const list = itemListLd(opts.items, { name: opts.name, url: opts.path });
  return {
    '@type': 'CollectionPage',
    '@id': `${url}#page`,
    name: opts.name,
    description: plainText(opts.description, 300),
    url,
    inLanguage: SITE_LANG,
    isPartOf: { '@id': `${SITE_ORIGIN}/#website` },
    mainEntity: list ? { '@id': `${url}#items` } : null,
    breadcrumb: opts.breadcrumb?.length ? { '@id': `${url}#breadcrumb` } : null
  };
}

/** The ItemList an ItemList inside CollectionPage.mainEntity points at. */
export function collectionItemsLd(name: string, path: string, items: ItemFacts[]): Ld | null {
  const list = itemListLd(items, { name, url: path });
  return list ? { ...list, '@id': `${abs(path)}#items` } : null;
}

export function aboutPageLd(brand: BrandFacts = {}): Ld {
  const url = `${SITE_ORIGIN}/about`;
  return {
    '@type': 'AboutPage',
    '@id': `${url}#page`,
    name: `دربارهٔ ${BRAND_FA}`,
    url,
    inLanguage: SITE_LANG,
    isPartOf: { '@id': `${SITE_ORIGIN}/#website` },
    about: { '@id': `${SITE_ORIGIN}/#organization` },
    mainEntity: organizationLd(brand),
    breadcrumb: { '@id': `${url}#breadcrumb` }
  };
}

/* --------------------------------------------------------------------- weblog */

export type NoteFacts = {
  slug: string;
  tag: string;
  title: string;
  text: string;
  /** The section the note points at. */
  href: string;
};

export function notePath(slug: string): string {
  return `/guides/${encodeURIComponent(slug)}`;
}

export function articleLd(note: NoteFacts): Ld {
  const url = abs(notePath(note.slug));
  return {
    '@type': 'Article',
    '@id': `${url}#article`,
    headline: plainText(note.title, 110),
    description: plainText(note.text, 200),
    articleBody: plainText(note.text, 1200),
    articleSection: note.tag,
    url,
    inLanguage: SITE_LANG,
    mainEntityOfPage: { '@type': 'WebPage', '@id': url },
    author: { '@id': `${SITE_ORIGIN}/#organization` },
    publisher: { '@id': `${SITE_ORIGIN}/#organization` },
    isPartOf: { '@type': 'Blog', '@id': `${SITE_ORIGIN}/weblog#blog` },
    about: { '@id': `${SITE_ORIGIN}/#organization` }
  };
}

export function blogLd(notes: NoteFacts[]): Ld {
  const url = `${SITE_ORIGIN}/weblog`;
  return {
    '@type': 'Blog',
    '@id': `${url}#blog`,
    name: `وبلاگ ${BRAND_FA}`,
    url,
    inLanguage: SITE_LANG,
    publisher: { '@id': `${SITE_ORIGIN}/#organization` },
    blogPost: notes.map((note) => ({ '@id': `${abs(notePath(note.slug))}#article` }))
  };
}

/* -------------------------------------------------------------------- guides */

export type GuideFacts = {
  slug: string;
  title: string;
  summary: string;
  intro: string;
  bodyText: string;
  topic?: string;
};

export function guidePath(slug: string): string {
  return `/guides/${encodeURIComponent(slug)}`;
}

/**
 * One guide as an Article. The author is the brand itself («ریتروهاب»), the language is fa-IR,
 * and neither datePublished nor dateModified is emitted: the guides carry no date, and an
 * invented one would be a false claim in the markup.
 */
export function guideArticleLd(guide: GuideFacts): Ld {
  const url = abs(guidePath(guide.slug));
  return {
    '@type': 'Article',
    '@id': `${url}#article`,
    headline: plainText(guide.title, 110),
    description: plainText(guide.summary || guide.intro, 200),
    articleBody: plainText(guide.bodyText, 5000),
    articleSection: guide.topic || 'راهنما',
    url,
    inLanguage: SITE_LANG,
    mainEntityOfPage: { '@type': 'WebPage', '@id': url },
    author: {
      '@type': 'Organization',
      '@id': `${SITE_ORIGIN}/#organization`,
      name: BRAND_FA,
      url: `${SITE_ORIGIN}/about`
    },
    publisher: { '@id': `${SITE_ORIGIN}/#organization` },
    isPartOf: { '@type': 'CollectionPage', '@id': `${SITE_ORIGIN}/guides#page` },
    about: { '@id': `${SITE_ORIGIN}/#organization` }
  };
}

/** The /guides index as a CollectionPage that owns its ItemList of every guide. */
export function guidesCollectionLd(items: ItemFacts[], opts: { name: string; description: string }): Ld[] {
  const path = '/guides';
  const page = collectionPageLd({
    name: opts.name,
    description: opts.description,
    path,
    items,
    breadcrumb: [{ name: 'راهنما', path }]
  });
  const list = collectionItemsLd(opts.name, path, items);
  return [page, ...(list ? [list] : []), breadcrumbLd([{ name: 'راهنما', path }])];
}

/* ------------------------------------------------------------- canonical views */

export type CanonicalView = { path: string; robots: string };

const KIND_VIEWS: Record<string, string> = {
  game: '/downloads?kind=game',
  mod: '/downloads?kind=mod',
  localization: '/downloads?kind=localization',
  tool: '/downloads?kind=tool'
};

function isDefaultSort(value: string | null): boolean {
  return !value || value === 'newest';
}

/**
 * /downloads with filters. A filtered URL canonicalises to the page that owns that view:
 * the kind pages, or the plain directory. A search query is noindex,follow and canonicalises
 * to the directory itself, because a result list is not a page of its own.
 */
export function downloadsView(url: URL): CanonicalView {
  const kind = (url.searchParams.get('kind') ?? '').trim();
  const source = (url.searchParams.get('source') ?? '').trim();
  const tag = (url.searchParams.get('tag') ?? '').trim();
  const q = (url.searchParams.get('q') ?? '').trim();
  if (q) return { path: '/downloads', robots: ROBOTS_NOINDEX };
  if (kind && KIND_VIEWS[kind] && !source && !tag && isDefaultSort(url.searchParams.get('sort'))) {
    return { path: KIND_VIEWS[kind], robots: '' };
  }
  return { path: '/downloads', robots: '' };
}

/**
 * A view that is always canonical to its base page (/games, /tags/<slug>): the tag chips and
 * the sort select only re-order the same content, so the base URL is what gets indexed.
 * `tagged` says whether the URL carries a filter, for the pages that want to say so.
 */
export function baseView(path: string, url: URL, keys: string[] = ['tag', 'kind', 'sort']): CanonicalView & { tagged: boolean } {
  const tagged = keys.some((key) => (url.searchParams.get(key) ?? '').trim() !== '');
  return { path, robots: '', tagged };
}
