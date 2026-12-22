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
  navigator.serviceWorker
    .register('/sw.js', { scope: '/', updateViaCache: 'none' })
    .then((registration) => {
      // Pick up a new worker straight away and check for updates on every load.
      registration.update().catch(() => {});
    })
    .catch(() => {
      /* Offline use is a bonus: a refused registration must never break the page. */
    });
  // After a deploy a fresh worker takes over: reload once so an old cached bundle can
  // never leave the page dark (owner 2026-12-23: black page in Opera).
  if (!window.sessionStorage.getItem('ritro_sw_reloaded')) {
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      try {
        window.sessionStorage.setItem('ritro_sw_reloaded', '1');
        window.location.reload();
      } catch { /* storage blocked: keep the page as it is */ }
    });
  }
}
