import type { LayoutServerLoad } from './$types';
import { defaultSiteContent, type SiteContent, type SourceSite } from '$lib/api';
import { apiBase } from '$lib/server/apiBase';

const SESSION_DAYS = 30;

// Release 49 (speed): site-content and sources are the same for every visitor and for
// minutes at a time. A short in-process TTL cache keeps a navigation from asking the API
// for them again on every page (the layout load runs on each navigation). Admin edits
// appear within this window; 30 seconds is short enough to feel live and long enough to
// make moving around the site cheap.
const SITE_DATA_TTL_MS = 30_000;
let siteContentCache: { value: SiteContent; at: number } | null = null;
let sourcesCache: { value: SourceSite[]; at: number } | null = null;
const fresh = <T>(entry: { value: T; at: number } | null): T | null =>
  entry && Date.now() - entry.at < SITE_DATA_TTL_MS ? entry.value : null;
const AUTH_TTL_MS = 15_000;
const authCache = new Map<string, { value: any; at: number }>();

export const load: LayoutServerLoad = async ({ fetch, cookies, url }) => {
  const SERVER_API = await apiBase();
  const cookieHeader = cookies.getAll().map((c) => `${c.name}=${c.value}`).join('; ');
  const withCookie = (headers: Record<string, string> = {}) => (cookieHeader ? { ...headers, cookie: cookieHeader } : headers);
  let siteContent: SiteContent = defaultSiteContent;
  let currentUser: { username: string; display_name?: string; avatar_url?: string; role?: string; public_id?: string; level?: number; show_level?: boolean } | null = null;

  try {
    const cachedContent = fresh(siteContentCache);
    if (cachedContent) {
      siteContent = cachedContent;
    } else {
      const response = await globalThis.fetch(SERVER_API + '/api/site-content', { headers: withCookie() });
      if (response.ok) {
        siteContent = await response.json() as SiteContent;
        siteContentCache = { value: siteContent, at: Date.now() };
      }
    }
  } catch { /* public site uses safe local defaults while API is unavailable */ }

  // The same-origin server fetch forwards the incoming HttpOnly session cookie.
  // Never expose the session token to page JavaScript or layout data.
  try {
    const cacheKey = cookieHeader || 'anon';
    const cachedAuth = authCache.get(cacheKey);
    let authPayload: any = null;
    if (cachedAuth && Date.now() - cachedAuth.at < AUTH_TTL_MS) {
      authPayload = cachedAuth.value;
    } else {
      const response = await globalThis.fetch(SERVER_API + '/api/auth/me', { headers: withCookie({ accept: 'application/json' }) });
      if (response.ok) {
        authPayload = await response.json();
        if (authCache.size > 500) authCache.clear();
        authCache.set(cacheKey, { value: authPayload, at: Date.now() });
      }
    }
    if (authPayload) {
      currentUser = authPayload.user ?? null;
      const sessionToken = cookies.get('ritro_session');
      if (sessionToken) {
        cookies.set('ritro_session', sessionToken, {
          path: '/',
          httpOnly: true,
          secure: url.protocol === 'https:',
          sameSite: 'lax',
          maxAge: SESSION_DAYS * 86400
        });
      }
    }
  } catch { /* anonymous state is expected for signed-out visitors */ }

  // The source-site registry (active rows only) feeds the site-wide footer on every page.
  let sources: SourceSite[] = [];
  try {
    const cachedSources = fresh(sourcesCache);
    if (cachedSources) {
      sources = cachedSources;
    } else {
      const response = await globalThis.fetch(SERVER_API + '/api/sources', { headers: withCookie() });
      if (response.ok) {
        const payload = await response.json();
        sources = (payload.items ?? []) as SourceSite[];
        sourcesCache = { value: sources, at: Date.now() };
      }
    }
  } catch { /* the footer simply shows no source list while the API is unavailable */ }

  // Release 102: the hreflang pair (?lang=en / ?lang=fa) renders the same URL in either
  // language for crawlers and shared links; otherwise the visitor's saved cookie decides.
  const langParam = (url.searchParams.get('lang') ?? '').toLowerCase();
  const localeCookie = cookies.get('ritro_locale');
  const locale = langParam === 'en' ? 'en' : langParam === 'fa' ? 'fa' : (localeCookie === 'en' ? 'en' : 'fa');
  // One fresh seed per request for the «نویز پیکسلی» background preset: the server-rendered
  // shell and the hydrated page draw the same pattern, and every refresh gets a new one.
  const bgSeed = Math.floor(Math.random() * 2147483646) + 1;
  return { siteContent, currentUser, sources, locale, bgSeed };
};
