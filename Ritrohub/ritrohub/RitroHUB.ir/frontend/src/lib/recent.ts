/**
 * Release 116: recent views and recent searches, kept only in the visitor's own browser.
 *
 * Nothing here talks to the server: views and searches live in localStorage so the site
 * stays light and no personal search history reaches the database. Every function is safe
 * to call during SSR (it becomes a no-op without a window).
 */

export type RecentView = {
  slug: string;
  title: string;
  cover: string;
  kind: string;
  kind_label: string;
  url: string;
  at: number;
};

const VIEWS_KEY = 'ritro_recent_views_v1';
const SEARCH_KEY = 'ritro_recent_searches_v1';
const MAX_VIEWS = 12;
const MAX_SEARCHES = 8;

function readJson<T>(key: string): T | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function writeJson(key: string, value: unknown): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode or a full quota: recent lists are a nice-to-have */
  }
}

/**
 * The query the visitor meant: Arabic yeh and kaf become Persian, the half-space and
 * extra spaces collapse to one space, and the length stays inside the 80-char field cap.
 */
export function normalizeQuery(raw: string): string {
  return String(raw ?? '')
    .replace(/\u064A/g, '\u06CC')
    .replace(/\u0643/g, '\u06A9')
    .replace(/\u200C/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 80);
}

export function getRecentViews(): RecentView[] {
  const list = readJson<RecentView[]>(VIEWS_KEY);
  if (!Array.isArray(list)) return [];
  return list.filter((item) => item && item.slug && item.url).slice(0, MAX_VIEWS);
}

export function rememberView(item: Omit<RecentView, 'at'>): void {
  if (typeof window === 'undefined' || !item.slug || !item.url) return;
  const list = getRecentViews().filter((entry) => entry.slug !== item.slug);
  list.unshift({ ...item, at: Date.now() });
  writeJson(VIEWS_KEY, list.slice(0, MAX_VIEWS));
}

export function clearRecentViews(): void {
  writeJson(VIEWS_KEY, []);
}

export function getRecentSearches(): string[] {
  const list = readJson<string[]>(SEARCH_KEY);
  if (!Array.isArray(list)) return [];
  return list.filter((term) => typeof term === 'string' && term.trim()).slice(0, MAX_SEARCHES);
}

export function rememberSearch(raw: string): void {
  const q = normalizeQuery(raw);
  if (typeof window === 'undefined' || q.length < 2) return;
  const list = getRecentSearches().filter((term) => term.toLowerCase() !== q.toLowerCase());
  list.unshift(q);
  writeJson(SEARCH_KEY, list.slice(0, MAX_SEARCHES));
}

export function clearRecentSearches(): void {
  writeJson(SEARCH_KEY, []);
}
