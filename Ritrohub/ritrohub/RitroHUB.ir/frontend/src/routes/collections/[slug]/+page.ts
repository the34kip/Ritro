import type { PageLoad } from './$types';
import { error } from '@sveltejs/kit';

/** /collections/<slug> — one public user collection. */
export const load: PageLoad = async ({ fetch, params, parent }) => {
  try {
    const response = await fetch(`/api/collections/${encodeURIComponent(params.slug)}`);
    if (response.status === 404) throw error(404, 'این مجموعه پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات مجموعه نیامد');
    const payload = await response.json();
    const layout = await parent();
    return { collection: payload, locale: layout.locale ?? 'fa', signedIn: Boolean(layout.currentUser) };
  } catch (cause) {
    if (cause && typeof cause === 'object' && 'status' in cause) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ یه بار دیگه بزن');
  }
};
