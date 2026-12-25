import type { RequestHandler } from './$types';
import { SITE_ORIGIN } from '$lib/seo';

/**
 * /feed.xml — an Atom feed of what is actually fresh: the newest approved listings, dated with
 * their last update (the newest patch entry) and falling back to their publish date.
 *
 * One request to /api/downloads, the same data the directory draws. No patch-only feed exists
 * in the API yet (the patch feed is per listing), so a listing's own update time is what this
 * feed carries; a note for CHANGES, not a claim.
 */
const LIMIT = 20;
const FEED_TITLE = 'تازه های ریتروهاب — بازی، مود و فارسی ساز';
const FEED_SUBTITLE = 'هر مطلبی که در دایرکتوری دانلود ریتروهاب منتشر یا به روز شده است.';

type Row = {
  slug: string;
  /** The canonical address the API builds: /<title-slug>/<Kind>/<id>. */
  url?: string;
  title: string;
  kind_label?: string;
  summary?: string;
  last_update_at?: string | null;
  published_at?: string | null;
  created_at?: string | null;
};

const esc = (value: string) =>
  String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&apos;');

const rfc3339 = (value: string | null | undefined): string | null => {
  if (!value) return null;
  const when = new Date(value);
  return Number.isNaN(when.getTime()) ? null : when.toISOString().replace(/\.\d{3}Z$/, 'Z');
};

export const GET: RequestHandler = async ({ fetch }) => {
  let rows: Row[] = [];
  try {
    const response = await fetch(`/api/downloads?limit=${LIMIT}&sort=newest`);
    if (response.ok) {
      const payload = await response.json();
      rows = ((payload.items ?? []) as Row[]).filter((row) => row?.slug);
    }
  } catch { /* an empty feed is still a valid feed; the next crawl gets the entries */ }

  const updated = rows.map((row) => rfc3339(row.last_update_at || row.published_at || row.created_at)).filter(Boolean) as string[];
  const feedUpdated = updated.length ? updated.reduce((a, b) => (a > b ? a : b)) : new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');

  const entries = rows
    .map((row) => {
      const link = `${SITE_ORIGIN}${String(row.url ?? '') || `/downloads/${encodeURIComponent(row.slug)}`}`;
      const when = rfc3339(row.last_update_at || row.published_at || row.created_at) || feedUpdated;
      const title = row.kind_label ? `${row.title} — ${row.kind_label}` : row.title;
      const summary = String(row.summary ?? '').trim();
      return (
        '  <entry>\n' +
        `    <id>${esc(link)}</id>\n` +
        `    <title>${esc(title)}</title>\n` +
        `    <link rel="alternate" type="text/html" href="${esc(link)}"/>\n` +
        `    <updated>${esc(when)}</updated>\n` +
        (summary ? `    <summary>${esc(summary)}</summary>\n` : '') +
        '  </entry>'
      );
    })
    .join('\n');

  const xml =
    '<?xml version="1.0" encoding="utf-8"?>\n' +
    '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="fa-IR">\n' +
    `  <id>${SITE_ORIGIN}/feed.xml</id>\n` +
    `  <title>${esc(FEED_TITLE)}</title>\n` +
    `  <subtitle>${esc(FEED_SUBTITLE)}</subtitle>\n` +
    `  <updated>${esc(feedUpdated)}</updated>\n` +
    `  <link rel="self" type="application/atom+xml" href="${SITE_ORIGIN}/feed.xml"/>\n` +
    `  <link rel="alternate" type="text/html" href="${SITE_ORIGIN}/downloads"/>\n` +
    '  <author><name>Ritro</name><uri>' + SITE_ORIGIN + '/about</uri></author>\n' +
    (entries ? `${entries}\n` : '') +
    '</feed>\n';

  return new Response(xml, {
    headers: { 'Content-Type': 'application/atom+xml; charset=utf-8', 'Cache-Control': 'public, max-age=900' }
  });
};
