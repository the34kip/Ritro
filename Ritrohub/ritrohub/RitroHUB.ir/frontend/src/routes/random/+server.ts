import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

/**
 * Release 116: /random — the «شانسی» button.
 *
 * Asks the public directory for a pool of approved listings and answers with a 302 to one
 * of them picked at random. No new backend and no database call of its own: it reuses
 * /api/downloads, so it stays as light as any directory page.
 */
export const GET: RequestHandler = async ({ url, fetch }) => {
  const kind = url.searchParams.get('kind') ?? '';
  const tag = url.searchParams.get('tag') ?? '';
  const params = new URLSearchParams({ limit: '60', sort: 'popular' });
  if (kind) params.set('kind', kind);
  if (tag) params.set('tag', tag);

  let items: any[] = [];
  try {
    const response = await fetch(`${url.origin}/api/downloads?${params.toString()}`);
    if (response.ok) {
      const payload = await response.json();
      items = (Array.isArray(payload?.items) ? payload.items : []).filter((item: any) => item?.url || item?.slug);
    }
  } catch {
    /* a dead API falls through to the directory */
  }

  if (!items.length) {
    const fallback = kind ? `/downloads?kind=${encodeURIComponent(kind)}` : '/downloads';
    throw redirect(303, fallback);
  }
  const pick = items[Math.floor(Math.random() * items.length)];
  const direct = String(pick.url ?? '').trim();
  const target = direct.startsWith('/') ? direct : `/downloads/${encodeURIComponent(String(pick.slug))}`;
  throw redirect(302, target);
};
