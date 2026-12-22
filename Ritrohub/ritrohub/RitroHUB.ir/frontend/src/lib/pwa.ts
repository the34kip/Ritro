/**
 * Service worker registration.
 *
 * Only in production builds (`dev` is false), and never on the admin panel or
 * the sign-in page. The worker itself (static/sw.js) also refuses to cache
 * /api, /admin, /auth and /data, so a worker that was already registered from
 * another page still leaves those routes untouched.
 */
import { browser, dev } from '$app/environment';

let started = false;

export function isPrivateRoute(pathname: string): boolean {
  return /^\/(admin|auth)(\/|$)/.test(pathname || '');
}

export function registerServiceWorker(pathname: string): void {
  if (!browser || dev || started) return;
  if (isPrivateRoute(pathname)) return;
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  started = true;
  navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
    /* Offline use is a bonus: a refused registration must never break the page. */
  });
}
