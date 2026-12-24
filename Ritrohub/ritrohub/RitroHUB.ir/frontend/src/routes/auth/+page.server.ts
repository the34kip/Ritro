import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { LOGIN_NEXT_COOKIE, cleanLauncherTarget, launcherLoginUrl } from '$lib/server/launcherLogin';

/**
 * OAuth callbacks (GitHub/Steam) land here. If this sign-in was started from the launcher's
 * /login?next=ritro://login, the session cookie is already set on this request, so send the
 * browser straight back to the launcher with the token.
 */
export const load: PageServerLoad = async ({ cookies }) => {
  const next = cleanLauncherTarget(cookies.get(LOGIN_NEXT_COOKIE));
  if (!next) return {};
  const session = cookies.get('ritro_session') || '';
  if (!session) return {};
  cookies.delete(LOGIN_NEXT_COOKIE, { path: '/' });
  throw redirect(303, launcherLoginUrl(next, session));
};
