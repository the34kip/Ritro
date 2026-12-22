/**
 * Where the SvelteKit server reaches FastAPI (release 48).
 *
 * The API_BASE env var wins when it is set. When it is not, the two loopback ports the
 * packaged stack uses are tried once and the one that answers /api/health is kept for the
 * rest of the process: 8010 (the dev default older releases wrote) and 8000 (what the Docker
 * compose and the no-Docker install listen on). Before this, a host whose API was on 8000
 * left every server-side read — site content, the layout, /api/* proxies — pointing at a
 * closed port, so the uploaded brand logo never reached the header while the page still
 * looked mostly fine on the client.
 */
const EXPLICIT = (process.env.API_BASE ?? '').trim().replace(/\/+$/, '');
const CANDIDATES = EXPLICIT
  ? [EXPLICIT]
  : ['http://127.0.0.1:8010', 'http://127.0.0.1:8000'];
const RETRY_AFTER_MS = 30_000;

let resolved = '';
let lastMiss = 0;

export async function apiBase(): Promise<string> {
  if (resolved) return resolved;
  if (lastMiss && Date.now() - lastMiss < RETRY_AFTER_MS) return CANDIDATES[0];
  for (const base of CANDIDATES) {
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 1500);
      const response = await globalThis.fetch(`${base}/api/health`, { signal: controller.signal });
      clearTimeout(timer);
      if (response.ok) {
        resolved = base;
        return base;
      }
    } catch { /* this port is not the API; try the next one */ }
  }
  lastMiss = Date.now();
  return CANDIDATES[0];
}
