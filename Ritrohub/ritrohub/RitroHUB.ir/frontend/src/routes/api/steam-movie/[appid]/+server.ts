import { json } from '@sveltejs/kit';

type Movie = { mp4?: Record<string, string>; webm?: Record<string, string> };
type CacheRow = { url: string; at: number };
const cache = new Map<string, CacheRow>();
const TTL = 24 * 60 * 60 * 1000;

export const GET = async ({ params, fetch }: { params: { appid: string }; fetch: typeof globalThis.fetch }) => {
  const appid = String(params.appid ?? '').replace(/\D/g, '').slice(0, 10);
  if (!appid) return json({ url: '' }, { status: 400, headers: { 'cache-control': 'no-store' } });
  const hit = cache.get(appid);
  if (hit && Date.now() - hit.at < TTL) {
    return json({ url: hit.url }, { headers: { 'cache-control': 'public, max-age=3600' } });
  }
  let url = '';
  try {
    const res = await fetch(`https://store.steampowered.com/api/appdetails?appids=${appid}&l=english`, {
      headers: { accept: 'application/json' }
    });
    if (res.ok) {
      const payload: any = await res.json();
      const data = payload?.[appid]?.data;
      const movies: Movie[] = Array.isArray(data?.movies) ? data.movies : [];
      for (const movie of movies) {
        const candidate = movie?.mp4?.['480'] || movie?.mp4?.['max'] || movie?.webm?.['480'] || movie?.webm?.['max'] || '';
        if (candidate && /^https:\/\//i.test(candidate)) { url = candidate; break; }
      }
    }
  } catch { /* no movie: the card keeps its cover */ }
  cache.set(appid, { url, at: Date.now() });
  return json({ url }, { headers: { 'cache-control': url ? 'public, max-age=3600' : 'public, max-age=300' } });
};
