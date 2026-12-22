import type { PageLoad } from './$types';
import { error, redirect } from '@sveltejs/kit';
import { canonicalTarget, listingAddressMatches } from '$lib/listingUrl';

/**
 * /<title-slug>/<Kind>/<id> — the one canonical address of a listing (R1 release6).
 *
 * The page loads by the numeric id through the SSR `/api` bridge. A stale slug, a
 * lowercased kind or another spelling is answered with a 301 to the API's canonical
 * address; the route only answers 404 when the API itself says 404. The slug is compared
 * decoded and in NFC, so percent-encoded Persian and NFD input never break a real link.
 */
export const load: PageLoad = async ({ fetch, params, url }) => {
  const id = Number(params.id);
  if (!Number.isInteger(id) || id < 1) throw error(404, 'این صفحه پیدا نشد');
  try {
    const response = await fetch(`/api/listings/${id}`);
    if (response.status === 404) throw error(404, 'این دانلود پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات این دانلود نیامد؛ یه بار دیگه امتحان کن');
    const payload = await response.json();
    const listing = payload.listing;
    const listingUrl = String(listing?.url ?? '').trim();
    if (!listingUrl.startsWith('/')) throw error(503, 'آدرس این مطلب نیامد؛ یه بار دیگه امتحان کن');
    if (!listingAddressMatches(listingUrl, params.slug, params.kind, params.id)) {
      throw redirect(301, canonicalTarget(listingUrl, url.search));
    }

    // The first five entries of the update feed: three are drawn, «بیشتر» shows the rest.
    let patches: unknown[] = [];
    let patchTotal = 0;
    const updates = await fetch(`/api/downloads/${encodeURIComponent(listing.slug)}/updates?limit=5`)
      .catch(() => null);
    if (updates && updates.ok) {
      const feed = await updates.json().catch(() => ({}));
      patches = feed.items ?? [];
      patchTotal = Number(feed.total ?? (feed.items ?? []).length ?? 0);
    }

    return {
      listing,
      related_game: payload.related_game ?? listing?.related_game ?? null,
      mods: payload.mods ?? [],
      related_mods: payload.related_mods ?? [],
      related_games: payload.related_games ?? [],
      similar: payload.similar ?? listing?.similar ?? [],
      comments_count: payload.comments_count ?? 0,
      favourites_count: payload.favourites_count ?? 0,
      patches,
      patchTotal
    };
  } catch (cause) {
    if (cause && typeof cause === 'object' && ('status' in cause || 'location' in cause)) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ اینترنتت رو چک کن و یه بار دیگه بزن');
  }
};
