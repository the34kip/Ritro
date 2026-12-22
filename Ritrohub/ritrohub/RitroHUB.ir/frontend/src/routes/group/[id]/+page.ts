import type { PageLoad } from './$types';
import { error } from '@sveltejs/kit';

/** /group/<id> — the public page of one approved upload group (release 81). */
export const load: PageLoad = async ({ fetch, params }) => {
  try {
    const response = await fetch(`/api/groups/${encodeURIComponent(params.id)}`, { credentials: 'include' });
    if (response.status === 404) throw error(404, 'این گروه پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات گروه نیامد');
    const payload = await response.json();
    return { group: payload };
  } catch (cause) {
    if (cause && typeof cause === 'object' && 'status' in cause) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ یه بار دیگه بزن');
  }
};
