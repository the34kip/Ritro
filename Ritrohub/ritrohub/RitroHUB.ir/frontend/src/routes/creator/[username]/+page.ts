import type { PageLoad } from './$types';
import { error } from '@sveltejs/kit';

/** /creator/<username> — public creator page: approved listings, submissions and GitHub projects. */
export const load: PageLoad = async ({ fetch, params, parent }) => {
  try {
    const response = await fetch(`/api/creators/${encodeURIComponent(params.username)}`);
    if (response.status === 404) throw error(404, 'این سازنده پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات سازنده نیامد');
    const payload = await response.json();
    const layout = await parent();
    return { creator: payload, locale: layout.locale ?? 'fa' };
  } catch (cause) {
    if (cause && typeof cause === 'object' && 'status' in cause) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ یه بار دیگه بزن');
  }
};
