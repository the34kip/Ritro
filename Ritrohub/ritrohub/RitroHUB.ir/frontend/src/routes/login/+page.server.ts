import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { apiBase } from '$lib/server/apiBase';
import { LOGIN_NEXT_COOKIE, LOGIN_NEXT_TTL, cleanLauncherTarget, launcherLoginUrl } from '$lib/server/launcherLogin';

/**
 * Quick sign-in for the desktop launcher: /login?next=ritro://login (or ritro://auth).
 *
 * Already signed in: go straight back to the launcher with the session token.
 * Signed out: remember the launcher target in a short-lived cookie and show the GitHub/Steam
 * buttons; the OAuth callback lands on /auth, whose server load sends the browser on to the
 * launcher once the new session cookie is set.
 */
export const load: PageServerLoad = async ({ url, cookies }) => {
  const next = cleanLauncherTarget(url.searchParams.get('next'));
  const session = cookies.get('ritro_session') || '';

  if (next) {
    cookies.set(LOGIN_NEXT_COOKIE, next, {
      path: '/',
      httpOnly: true,
      sameSite: 'lax',
      secure: url.protocol === 'https:',
      maxAge: LOGIN_NEXT_TTL
    });
    if (session) {
      cookies.delete(LOGIN_NEXT_COOKIE, { path: '/' });
      throw redirect(303, launcherLoginUrl(next, session));
    }
  }

  let options: { steam?: boolean; github?: boolean } = {};
  try {
    const response = await globalThis.fetch(`${await apiBase()}/api/auth/options`, {
      headers: { accept: 'application/json' }
    });
    if (response.ok) options = await response.json();
  } catch {
    /* the buttons stay visible; the API answers with its own error if a provider is off */
  }
  return { next, steamReady: Boolean(options.steam), githubReady: Boolean(options.github) };
};
