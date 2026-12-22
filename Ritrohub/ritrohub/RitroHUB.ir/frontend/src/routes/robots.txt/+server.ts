import type { RequestHandler } from './$types';
import { SITE_ORIGIN } from '$lib/seo';

/**
 * robots.txt — the public tree stays open; the private and duplicate views stay out; the
 * sitemap is named with the real domain, from the same constant the pages use.
 *
 * Private mode leaves this file alone on purpose: the public pages only ever answer with the
 * poster, which carries its own `noindex`, so there is nothing here for a crawler to reach.
 *
 * /search carries `<meta name="robots" content="noindex,follow">` as well, so a result list
 * that does get crawled is still not indexed. /support, /account, /admin and /auth keep
 * their own noindex; they are disallowed here too where crawling them has no value.
 */
const OPEN = [
  'User-agent: *',
  'Allow: /',
  'Disallow: /api',
  'Disallow: /admin',
  'Disallow: /account',
  'Disallow: /auth',
  'Disallow: /support',
  '',
  `Sitemap: ${SITE_ORIGIN}/sitemap.xml`,
  ''
].join('\n');

export const GET: RequestHandler = () =>
  new Response(OPEN, {
    headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'public, max-age=3600' }
  });
