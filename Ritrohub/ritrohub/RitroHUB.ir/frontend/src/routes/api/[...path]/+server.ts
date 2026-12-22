import type { RequestHandler } from './$types';
import { apiBase } from '$lib/server/apiBase';

/**
 * Server-side bridge for relative `/api/...` loads (R1 release6).
 *
 * SvelteKit's `fetch('/api/...')` during SSR is handled inside the SvelteKit server, not by
 * nginx, so without this endpoint it never reached FastAPI (and `/api/listings/2` even
 * collided with the `[slug]/[kind]/[id]` page route). In the browser nginx (or Vite's dev
 * proxy) answers `/api` first, so this file only runs for SSR and internal fetches.
 *
 * Release 48: the base comes from $lib/server/apiBase — API_BASE when set, else whichever of
 * the two packaged loopback ports answers /api/health, so the host's API is always found.
 */
const handler: RequestHandler = async ({ request, params, url }) => {
  const target = `${await apiBase()}/api/${params.path}${url.search}`;
  const headers = new Headers();
  for (const [key, value] of request.headers) {
    const lower = key.toLowerCase();
    if (lower === 'host' || lower === 'connection' || lower === 'content-length') continue;
    headers.set(key, value);
  }
  const method = request.method.toUpperCase();
  const body = method === 'GET' || method === 'HEAD' ? undefined : await request.arrayBuffer();
  let response: Response;
  try {
    response = await globalThis.fetch(target, { method, headers, body, redirect: 'manual' });
  } catch {
    return new Response(JSON.stringify({ detail: 'به سرور وصل نشدیم؛ یه بار دیگه امتحان کن' }), {
      status: 503,
      headers: { 'content-type': 'application/json; charset=utf-8' }
    });
  }
  const outHeaders = new Headers(response.headers);
  outHeaders.delete('content-encoding');
  outHeaders.delete('content-length');
  outHeaders.delete('transfer-encoding');
  return new Response(response.body, { status: response.status, headers: outHeaders });
};

export const GET = handler;
export const POST = handler;
export const PUT = handler;
export const PATCH = handler;
export const DELETE = handler;
export const HEAD = handler;
export const OPTIONS = handler;
