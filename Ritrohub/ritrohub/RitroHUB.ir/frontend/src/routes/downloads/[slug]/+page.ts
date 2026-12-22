import type { PageLoad } from './$types';
import { error, redirect } from '@sveltejs/kit';

/**
 * /downloads/<slug> — the address every listing had before R1-lite23.
 *
 * It answers with a permanent redirect (301) to the canonical /<title-slug>/<Kind>/<id>, so
 * an old bookmark, a cached Google result or a link someone pasted keeps working and the new
 * address is the one that gets indexed. The query string (?platform=pc, ?page=2) travels with
 * it. A listing whose slug no longer exists is still a 404.
 */
export const load: PageLoad = async ({ fetch, params, url }) => {
  try {
    const response = await fetch(`/api/downloads/${encodeURIComponent(params.slug)}`);
    if (response.status === 404) throw error(404, 'این دانلود پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات این دانلود نیامد؛ یه بار دیگه امتحان کن');
    const payload = await response.json();
    const target = String(payload?.listing?.url ?? '').trim();
    if (!target.startsWith('/')) throw error(404, 'این دانلود پیدا نشد');
    throw redirect(301, `${target}${url.search}`);
  } catch (cause) {
    // A redirect or an error thrown above must travel as it is; only a dead connection is ours.
    if (cause && typeof cause === 'object' && ('status' in cause || 'location' in cause)) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ اینترنتت رو چک کن و یه بار دیگه بزن');
  }
};
