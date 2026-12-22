import type { PageLoad } from './$types';
import { error } from '@sveltejs/kit';

/** /member/<public id> — the page anyone sees for an account: name, join month, public numbers. */
export const load: PageLoad = async ({ fetch, params }) => {
  try {
    const response = await fetch(`/api/members/${encodeURIComponent(params.public_id)}`);
    if (response.status === 404) throw error(404, 'این حساب پیدا نشد');
    if (!response.ok) throw error(response.status, 'اطلاعات حساب نیامد');
    const payload = await response.json();
    return { member: payload.member ?? payload, locale: payload.locale ?? 'fa' };
  } catch (cause) {
    if (cause && typeof cause === 'object' && 'status' in cause) throw cause;
    throw error(503, 'به سرور وصل نشدیم؛ یه بار دیگه بزن');
  }
};
