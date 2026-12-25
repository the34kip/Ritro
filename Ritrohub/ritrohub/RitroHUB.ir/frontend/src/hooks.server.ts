import type { Handle } from '@sveltejs/kit';
import { maintenanceHtml } from '$lib/server/maintenance';
import { apiBase } from '$lib/server/apiBase';

/**
 * Release 118: maintenance gate. While maintenance mode is on (the admin toggle or the
 * MAINTENANCE_MODE env flag in the API), every public page gets the 503 maintenance page
 * instead of the site; admins (session cookie) and the bypass cookie/key still see the
 * full site. The state comes from GET /api/maintenance/status, which also answers whether
 * this visitor is allowed through.
 *
 * Release 121: /auth stays open. The API maintenance gate already lets the sign-in routes
 * through so an admin can log in, but this page gate returned the 503 maintenance page for
 * /auth itself — a signed-out admin (or anyone with a fresh browser) could never reach the
 * login page while maintenance was on. The auth page only renders the GitHub/Steam buttons
 * and asks /api/auth/options (which is open), so it exposes nothing while the site is closed.
 *
 * /login stays open too: the desktop launcher's quick sign-in lands there (and returns on
 * ritro://login?token=...), the same as /auth.
 */
const MAINT_COOKIE = 'ritro_maint';
const MAINT_QUERY = 'maint_key';
const OPEN_PREFIXES = ['/_app/', '/app/', '/assets/', '/favicon', '/manifest.webmanifest', '/sw.js', '/offline.html', '/robots.txt', '/auth', '/login', '/share/'];

function isOpenPath(pathname: string): boolean {
  return OPEN_PREFIXES.some((prefix) => pathname.startsWith(prefix));
}

type MaintStatus = { maintenance: boolean; bypass: boolean };

const MAINT_TTL_MS = 15_000;
const maintCache = new Map<string, { value: MaintStatus; at: number }>();

async function fetchMaintenanceStatus(url: URL, request: Request): Promise<MaintStatus | null> {
  try {
    const ck = `${url.searchParams.get(MAINT_QUERY) ?? ''}|${request.headers.get('cookie') ?? ''}`;
    const hit = maintCache.get(ck);
    if (hit && Date.now() - hit.at < MAINT_TTL_MS) return hit.value;
    const base = await apiBase();
    const target = new URL('/api/maintenance/status', base);
    const key = url.searchParams.get(MAINT_QUERY);
    if (key) target.searchParams.set(MAINT_QUERY, key);
    const headers: Record<string, string> = { accept: 'application/json' };
    const cookie = request.headers.get('cookie');
    if (cookie) headers.cookie = cookie;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1500);
    try {
      const response = await globalThis.fetch(target.toString(), { headers, signal: controller.signal });
      if (!response.ok) return null;
      const data = (await response.json()) as Partial<MaintStatus>;
      const value = { maintenance: !!data.maintenance, bypass: !!data.bypass };
      if (maintCache.size > 1000) maintCache.clear();
      maintCache.set(ck, { value, at: Date.now() });
      return value;
    } finally {
      clearTimeout(timer);
    }
  } catch {
    return null;
  }
}

/**
 * Release 104: the merged and removed pages keep their old addresses alive with a 301 to the
 * one place that owns the content now. Every redirect happens before a route could 404, so
 * an old share link or a saved tab never lands on an empty page.
 */
const FIXED: Record<string, string> = {
  '/account/library': '/account',
  '/search': '/downloads',
  '/games': '/downloads?kind=game',
  '/mods': '/downloads?kind=mod',
  '/localizations': '/downloads?kind=localization',
  '/tools': '/downloads?kind=tool',
  '/weblog': '/guides',
  '/terms': '/rules#terms',
  '/contact': '/support',
  '/feedback': '/support',
  '/upload': '/submit',
  '/mods/new': '/submit',
  '/add-mod': '/submit',
  '/community': '/downloads',
  '/admin/community': '/admin',
  '/admin/drafts': '/admin/downloads?status=draft',
  '/admin/companies': '/admin/sources?tab=companies',
  '/admin/groups': '/admin/users?tab=groups',
  '/admin/media': '/admin/identity?tab=media',
  '/admin/reports': '/admin/inbox?tab=reports',
  '/admin/feedback': '/admin/inbox?tab=feedback',
  '/admin/support': '/admin/inbox?tab=support'
};

/** Old filter params that still make sense at the destination. */
const KEEP_PARAMS: Record<string, string[]> = {
  '/search': ['q', 'kind', 'source', 'tag', 'sort'],
  '/games': ['q', 'tag', 'source', 'sort'],
  '/mods': ['q', 'tag', 'source', 'sort'],
  '/localizations': ['q', 'tag', 'source', 'sort'],
  '/tools': ['q', 'tag', 'source', 'sort'],
  '/feedback': ['kind', 'listing', 'item']
};

function redirectTarget(pathname: string, search: URLSearchParams): string | null {
  const path = pathname.replace(/\/+$/, '') || '/';
  if (FIXED[path]) {
    const base = FIXED[path];
    const keep = KEEP_PARAMS[path];
    if (!keep) {
      // /search with ?q= becomes the directory search: move the query over.
      if (path === '/search' && search.toString()) {
        const [to, hash = ''] = base.split('#');
        const params = new URLSearchParams();
        for (const key of keep ?? []) {
          const value = search.get(key);
          if (value) params.set(key, value);
        }
        const qs = params.toString();
        return to + (qs ? `?${qs}` : '') + (hash ? `#${hash}` : '');
      }
      return base;
    }
    const [to, hash = ''] = base.split('#');
    const params = new URLSearchParams();
    for (const key of keep) {
      const value = search.get(key);
      if (value) params.set(key, value);
    }
    const qs = params.toString();
    return to + (qs ? `?${qs}` : '') + (hash ? `#${hash}` : '');
  }
  if (path.startsWith('/community/')) return '/downloads';
  if (path.startsWith('/weblog/')) return '/guides/' + path.slice('/weblog/'.length);
  if (path.startsWith('/company/')) {
    const slug = decodeURIComponent(path.slice('/company/'.length));
    return `/downloads?company=${encodeURIComponent(slug)}`;
  }
  return null;
}

export const handle: Handle = async ({ event, resolve }) => {
  const target = redirectTarget(event.url.pathname, event.url.searchParams);
  if (target) {
    return new Response(null, { status: 301, headers: { Location: target } });
  }
  const { pathname, searchParams } = event.url;
  if (!isOpenPath(pathname) && !pathname.startsWith('/api/')) {
    // Release 119: no localhost check. The web container runs with ORIGIN pointing at the
    // loopback API, so event.url.hostname can look like 127.0.0.1 for a real visitor and
    // the gate was skipped entirely. Only the admin session cookie or the bypass key/cookie
    // opens the site while maintenance is on.
    const status = await fetchMaintenanceStatus(event.url, event.request);
    if (status && status.maintenance) {
      // Link-preview crawlers (Telegram, X/Twitter, Facebook, Discord, Slack, WhatsApp,
      // LinkedIn) read the page HTML so shared listing links show their Open Graph card,
      // even while maintenance hides the site from people.
      const ua = event.request.headers.get('user-agent') || '';
      if (/(TelegramBot|Twitterbot|facebookexternalhit|Discordbot|Slackbot|LinkedInBot|WhatsApp|Embedly|SkypePreview|Pinterest|redditbot|Bluesky)/i.test(ua)) {
        return resolve(event);
      }
      const keyParam = searchParams.get(MAINT_QUERY);
      if (keyParam && status.bypass) {
        // A valid bypass link: remember it in a cookie, then go to the clean address.
        const clean = new URL(event.url);
        clean.searchParams.delete(MAINT_QUERY);
        const secure = event.url.protocol === 'https:' ? '; Secure' : '';
        return new Response(null, {
          status: 302,
          headers: {
            location: clean.pathname + clean.search,
            'set-cookie': `${MAINT_COOKIE}=${encodeURIComponent(keyParam)}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax${secure}`
          }
        });
      }
      if (!status.bypass) {
        if ((event as { isDataRequest?: boolean }).isDataRequest) {
          return new Response(JSON.stringify({ type: 'redirect', location: '/' }), {
            status: 200,
            headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' }
          });
        }
        return new Response(maintenanceHtml(), {
          status: 503,
          headers: {
            'content-type': 'text/html; charset=utf-8',
            'cache-control': 'no-store',
            'retry-after': '3600',
            'x-robots-tag': 'noindex'
          }
        });
      }
    }
  }
  return resolve(event);
};
