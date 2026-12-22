import type { RequestHandler } from './$types';
import { apiBase } from '$lib/server/apiBase';

/**
 * /data/uploads/<path> — the uploaded site images (brand logo, trust badge, listing covers,
 * gallery, ads), served on the site's own origin (release 48).
 *
 * nginx normally sends /data/ straight to FastAPI, which mounts the folder. On a host where
 * the proxy still sends /data/ to SvelteKit, this route answers instead: it asks the API for
 * the same file and streams it back, so `/data/uploads/brand/<name>.png` — the address the
 * identity panel stores as the brand logo — renders the same in the header, the footer and
 * every <img> on the page. Only files under uploads/ are forwarded; anything else is a 404.
 */
const TYPES: Record<string, string> = {
  png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp',
  gif: 'image/gif', svg: 'image/svg+xml', avif: 'image/avif', ico: 'image/x-icon'
};

const cleanParts = (raw: string) => String(raw ?? '')
  .split('/')
  .map((part) => part.trim())
  .filter((part) => part && part !== '.' && part !== '..');

const handler: RequestHandler = async ({ params, request }) => {
  const parts = cleanParts(params.path ?? '');
  if (!parts.length || parts.some((part) => part.startsWith('.'))) {
    return new Response('Not found', { status: 404 });
  }
  const target = `${await apiBase()}/data/uploads/${parts.map(encodeURIComponent).join('/')}`;
  let response: Response;
  try {
    response = await globalThis.fetch(target, { method: request.method === 'HEAD' ? 'HEAD' : 'GET' });
  } catch {
    return new Response('Upstream unavailable', { status: 503 });
  }
  if (!response.ok) {
    return new Response(response.status === 404 ? 'Not found' : 'Upstream error', {
      status: response.status === 404 ? 404 : 502
    });
  }
  const extension = (parts[parts.length - 1].split('.').pop() ?? '').toLowerCase();
  const headers = new Headers();
  headers.set('Content-Type', response.headers.get('content-type') || TYPES[extension] || 'application/octet-stream');
  headers.set('Cache-Control', 'public, max-age=86400');
  headers.set('X-Content-Type-Options', 'nosniff');
  const length = response.headers.get('content-length');
  if (length) headers.set('Content-Length', length);
  return new Response(request.method === 'HEAD' ? null : response.body, { status: 200, headers });
};

export const GET = handler;
export const HEAD = handler;
