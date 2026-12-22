import type { PageLoad } from './$types';
import { error, redirect } from '@sveltejs/kit';
import { canonicalTarget, listingAddressMatches } from '$lib/listingUrl';

/**
 * /<title-slug>/<Kind>/<id>/updates — the whole patch feed of one listing.
 *
 * Same canonical check as the listing page: the API by id, a 301 for any other slug or
 * kind, and a 404 only when the API says 404.
 */
const PAGE_SIZE = 20;

export const load: PageLoad = async ({ fetch, params, url }) => {
  const page = Math.max(1, Number(url.searchParams.get('page') ?? 1) || 1);
  const id = Number(params.id);
  if (!Number.isInteger(id) || id < 1) throw error(404, 'این صفحه پیدا نشد');
  try {
    const listingResponse = await fetch(`/api/listings/${id}`);
    if (listingResponse.status === 404) throw error(404, 'این دانلود پیدا نشد');
    if (!listingResponse.ok) throw error(listingResponse.status, 'اطلاعات این دانلود نیامد؛ یه بار دیگه امتحان کن');
    const payload = await listingResponse.json();
    const listing = payload.listing;
    const base = String(listing?.url ?? '').trim();
    if (!base.startsWith('/')) throw error(503, 'آدرس این مطلب نیامد؛ یه بار دیگه امتحان کن');
    if (!listingAddressMatches(base, params.slug, params.kind, params.id)) {
      const query = new URLSearchParams(url.searchParams);
      const suffix = query.toString() ? `?${query.toString()}` : '';
      throw redirect(301, canonicalTarget(`${base}/updates`, suffix));
    }

    const updatesResponse = await fetch(
      `/api/downloads/${encodeURIComponent(listing.slug)}/updates?limit=${PAGE_SIZE}&offset=${(page - 1) * PAGE_SIZE}`
    );
    if (!updatesResponse.ok) throw error(updatesResponse.status, 'تغییرات نیامد؛ یه بار دیگه بزن');
    const updates = await updatesResponse.json();
    return {
      listing,
      patches: updates.items ?? [],
      total: Number(updates.total ?? 0),
      page,
      pageSize: PAGE_SIZE
    };
  } catch (cause) {
    if (cause && typeof cause === 'object' && ('status' in cause || 'location' in cause)) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ اینترنتت رو چک کن و یه بار دیگه بزن');
  }
};
