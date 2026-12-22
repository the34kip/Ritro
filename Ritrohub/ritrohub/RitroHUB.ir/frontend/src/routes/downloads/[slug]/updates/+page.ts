import type { PageLoad } from './$types';
import { error, redirect } from '@sveltejs/kit';

/**
 * /downloads/<slug>/updates — the old address of a listing's patch feed.
 *
 * The feed now lives under the canonical address (/<slug>/<Kind>/<id>/updates), so this
 * loader answers with a 301 to it and never draws the page itself. The page number and any
 * other query travel with the redirect.
 */
export const load: PageLoad = async ({ fetch, params, url }) => {
  try {
    const response = await fetch(`/api/downloads/${encodeURIComponent(params.slug)}`);
    if (response.status === 404) throw error(404, 'این دانلود پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات این دانلود نیامد؛ یه بار دیگه امتحان کن');
    const payload = await response.json();
    const target = String(payload?.listing?.url ?? '').trim();
    if (!target.startsWith('/')) throw error(404, 'این دانلود پیدا نشد');
    throw redirect(301, `${target}/updates${url.search}`);
  } catch (cause) {
    if (cause && typeof cause === 'object' && ('status' in cause || 'location' in cause)) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ اینترنتت رو چک کن و یه بار دیگه بزن');
  }
};
