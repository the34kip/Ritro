/**
 * Desktop launcher quick sign-in helpers.
 *
 * The launcher opens ``/login?next=ritro://login`` in the browser. After the visitor signs
 * in through GitHub or Steam (or is already signed in), the site sends the browser back on
 * the ``ritro://`` protocol with the session token so the launcher can sign in without a
 * copy-pasted API token. Only the two launcher targets are accepted, never an arbitrary URL.
 */
export const LOGIN_NEXT_COOKIE = 'ritro_login_next';
export const LOGIN_NEXT_TTL = 900;

export function cleanLauncherTarget(raw: string | null | undefined): string {
  const value = String(raw || '').trim();
  if (value === 'ritro://login' || value.startsWith('ritro://login?') || value.startsWith('ritro://login/')) {
    return 'ritro://login';
  }
  if (value === 'ritro://auth' || value.startsWith('ritro://auth?') || value.startsWith('ritro://auth/')) {
    return 'ritro://auth';
  }
  return '';
}

export function launcherLoginUrl(target: string, sessionToken: string): string {
  const query = new URLSearchParams();
  query.set('token', sessionToken);
  query.set('cookie', `ritro_session=${sessionToken}`);
  return `${target}?${query.toString()}`;
}
