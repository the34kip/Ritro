import type { RequestHandler } from './$types';
import { notes } from '$lib/weblog';
import { guides } from '$lib/guides';
import { SITE_ORIGIN } from '$lib/seo';

/**
 * sitemap.xml — only URLs that are meant to be indexed, each with the newest timestamp the
 * data actually has.
 *
 * In:   homepage, /downloads, /tags, /about, /rules, /support, /bot, /guides and every guide and note,
 *       every approved listing, every approved tag, and a listing's updates page when it is
 *       the only place holding that listing's full patch feed (more than five entries).
 * Out:  /search, /support, /account, /admin, /auth — and anything whose
 *       status is not "approved", because the API only ever returns approved listings.
 *       A filtered view is never listed either: it canonicalises to its base page.
 */
const BASE = SITE_ORIGIN;
const LISTING_PAGE = 60; // the API's own cap on /api/downloads
const ESC = (value: string) =>
  value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');

type Row = {
  slug: string;
  /** The canonical address the API builds: /<title-slug>/<Kind>/<id>. */
  url?: string;
  title: string;
  kind?: string;
  patch_count?: number;
  last_update_at?: string | null;
  published_at?: string | null;
  created_at?: string | null;
};

const stamp = (row: Row): string => row.last_update_at || row.published_at || row.created_at || '';

function newest(rows: Row[]): string {
  let best = '';
  for (const row of rows) {
    const value = stamp(row);
    if (value && value > best) best = value;
  }
  return best;
}

export const GET: RequestHandler = async ({ fetch }) => {
  // Every approved listing, a page at a time (a directory of this size needs two or three).
  const listings: Row[] = [];
  try {
    // Release 102: page through every approved listing (each page is the API's own cap of
    // 60), with a generous safety ceiling so the sitemap never silently stops at 600.
    const MAX_LISTINGS = 30000;
    for (let offset = 0; offset < MAX_LISTINGS; offset += LISTING_PAGE) {
      const response = await fetch(`/api/downloads?limit=${LISTING_PAGE}&offset=${offset}&sort=newest`);
      if (!response.ok) break;
      const payload = await response.json();
      const page = (payload.items ?? []) as Row[];
      listings.push(...page.filter((row) => row?.slug));
      if (page.length < LISTING_PAGE) break;
    }
  } catch { /* the fixed pages below stay listed; the listings catch up on the next crawl */ }

  const tags: { name: string; slug: string }[] = [];
  try {
    const response = await fetch('/api/tags?limit=2000');
    if (response.ok) {
      const payload = await response.json();
      tags.push(...((payload.items ?? []) as { name: string; slug: string }[]).filter((tag) => tag?.slug));
    }
  } catch { /* tag pages are optional */ }

  // Release 110: public user collections, newest first (public pages, so crawlable).
  const collections: { slug: string; updated_at?: string | null; created_at?: string | null }[] = [];
  try {
    const response = await fetch('/api/collections?limit=60');
    if (response.ok) {
      const payload = await response.json();
      collections.push(...((payload.items ?? []) as { slug: string }[]).filter((row) => row?.slug));
    }
  } catch { /* collections are optional in the sitemap */ }

  const feedStamp = newest(listings);
  const entries: { loc: string; lastmod: string; priority: string }[] = [];
  const add = (path: string, lastmod = '', priority = '0.6') => entries.push({ loc: BASE + path, lastmod, priority });

  const kindStamp = (kind: string) => newest(listings.filter((row) => row.kind === kind));
  add('/', feedStamp, '1.0');
  add('/downloads', feedStamp, '0.9');
  add('/tags', '', '0.6');
  add('/bot', '', '0.6');
  add('/support', '', '0.4');
  add('/guides', '', '0.6');
  add('/about', '', '0.5');
  add('/rules', '', '0.5');
  add('/collections', '', '0.6');
  add('/github', '', '0.5');
  for (const row of collections) {
    add(`/collections/${encodeURIComponent(row.slug)}`, row.updated_at || row.created_at || '', '0.5');
  }

  for (const note of notes) add(`/guides/${encodeURIComponent(note.slug)}`, '', '0.4');
  for (const guide of guides) add(`/guides/${encodeURIComponent(guide.slug)}`, '', '0.5');
  for (const tag of tags) add(`/tags/${encodeURIComponent(tag.slug)}`, '', '0.5');
  for (const row of listings) {
    const lastmod = stamp(row);
    const path = String(row.url ?? '') || `/downloads/${encodeURIComponent(row.slug)}`;
    add(path, lastmod, '0.9');
    if (Number(row.patch_count ?? 0) > 5) {
      add(`${path}/updates`, row.last_update_at || lastmod, '0.5');
    }
  }

  const seen = new Set<string>();
  const unique = entries.filter((entry) => (seen.has(entry.loc) ? false : (seen.add(entry.loc), true)));
  const xml =
    '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    unique
      .map(
        (entry) =>
          `  <url><loc>${ESC(entry.loc)}</loc>${entry.lastmod ? `<lastmod>${ESC(entry.lastmod)}</lastmod>` : ''}<priority>${entry.priority}</priority></url>`
      )
      .join('\n') +
    '\n</urlset>\n';

  return new Response(xml, {
    headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=900' }
  });
};
