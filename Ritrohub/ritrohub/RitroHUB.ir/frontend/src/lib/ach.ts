/* Achievement helpers (release 108).
 *
 * Icons are never hotlinked from Steam's CDN in the browser: the API serves
 * /api/achievements/icon/<appid>/<hash> from its own cache, so the same path works
 * for every visitor. Definitions follow the Achievement Watcher Next (AWNext)
 * field names (name, displayName, description, hidden, icon, icongray).
 */
export type AchItem = {
  api_name: string;
  unlocked: boolean;
  unlocked_at?: string | null;
  icon_hash?: string;
  icon_url?: string;
  icon_proxy?: string;
  displayName?: string;
  display_name?: string;
  description?: string;
  hidden?: boolean;
};

export type AchGame = {
  appid: number;
  game_title: string;
  total: number;
  unlocked: number;
  percent: number;
  achievements: AchItem[];
};

export type AchSummary = {
  total: number;
  unlocked: number;
  percent: number;
  games_count: number;
  games: AchGame[];
};

export type AchDefinition = {
  name: string;
  displayName: string;
  description: string;
  hidden: boolean;
  icon: string;
  icongray: string;
};

const HASH_RE = /^[0-9a-fA-F]{1,80}$/;

export function achIcon(appid: number, item: AchItem): string {
  const hash = String(item?.icon_hash ?? '').trim();
  if (appid && HASH_RE.test(hash)) return `/api/achievements/icon/${appid}/${hash}`;
  const proxy = String(item?.icon_proxy ?? '').trim();
  if (proxy.startsWith('/api/') || proxy.startsWith('/data/')) return proxy;
  const url = String(item?.icon_url ?? '').trim();
  if (url.startsWith('/') || /^https:\/\//i.test(url)) return url;
  return '';
}

export function achLabel(item: AchItem): string {
  return String(item?.display_name || item?.displayName || item?.api_name || '').trim();
}

export function achDate(iso?: string | null): string {
  if (!iso) return '';
  try {
    return new Intl.DateTimeFormat('fa-IR', { year: 'numeric', month: 'short', day: 'numeric' }).format(new Date(iso));
  } catch {
    return '';
  }
}
