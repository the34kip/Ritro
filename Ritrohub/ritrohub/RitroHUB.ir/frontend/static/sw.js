/*
 * Ritro service worker.
 *
 *   static assets  -> cache-first (/_app/*, /assets/*, fonts, images, manifest)
 *   pages          -> network-first, falling back to the last cached copy, then /offline.html
 *   app shell      -> /offline.html and the 404 drawing are precached so offline has a face
 *
 * Never cached, never intercepted:
 *   /api/*       (every API response)
 *   /admin*      (the panel)
 *   /auth*       (sign-in)
 *   /data/*      (uploads and storage files)
 *   non-GET requests, cross-origin requests and Range requests
 *
 * Bump VERSION to drop every old cache on the next visit.
 */
const VERSION = 'ritro-v8';
const STATIC_CACHE = `ritro-static-${VERSION}`;
const PAGE_CACHE = `ritro-pages-${VERSION}`;
const PAGE_CACHE_LIMIT = 20;

const SHELL = [
  '/offline.html',
  '/assets/404-art.png?v=3',
  '/assets/offline-art.webp',
  '/assets/offline-art.png',
  '/assets/brand/bg-tile.jpg?v=8',
  '/manifest.webmanifest',
  '/manifest-mobile.webmanifest',
  '/assets/brand/website/ritrohub-tile-48.png?v=4',
  '/assets/brand/website/ritrohub-tile-96.png?v=4',
  '/assets/brand/website/ritrohub-tile-180.png?v=4',
  '/assets/brand/website/ritrohub-tile-192.png?v=4',
  '/assets/brand/website/ritrohub-tile-256.png?v=4',
  '/assets/brand/website/ritrohub-tile-512.png?v=4'
];

const NEVER_CACHE_PREFIXES = ['/api', '/admin', '/auth', '/data'];

function isNeverCached(url) {
  if (url.origin !== self.location.origin) return true;
  return NEVER_CACHE_PREFIXES.some(
    (prefix) => url.pathname === prefix || url.pathname.startsWith(prefix + '/')
  );
}

function isStaticAsset(url, request) {
  if (url.pathname.startsWith('/_app/')) return true;
  if (url.pathname.startsWith('/assets/')) return true;
  if (url.pathname === '/manifest.webmanifest' || url.pathname === '/manifest-mobile.webmanifest') return true;
  return ['style', 'script', 'font', 'image'].includes(request.destination);
}

function offlineResponse() {
  return caches.match('/offline.html').then(
    (cached) =>
      cached ||
      new Response('آفلاین — اتصال به اینترنت برقرار نیست.', {
        status: 503,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' }
      })
  );
}

async function trimPageCache(cache) {
  const keys = await cache.keys();
  if (keys.length <= PAGE_CACHE_LIMIT) return;
  for (const key of keys.slice(0, keys.length - PAGE_CACHE_LIMIT)) {
    await cache.delete(key).catch(() => {});
  }
}

async function cacheFirstStatic(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  try {
    const response = await fetch(request);
    if (response && response.ok && response.type === 'basic') {
      cache.put(request, response.clone()).catch(() => {});
    }
    return response;
  } catch {
    const loose = await caches.match(request, { ignoreSearch: true });
    if (loose) return loose;
    return new Response('', { status: 504, statusText: 'offline' });
  }
}

async function networkFirstPage(request) {
  const cache = await caches.open(PAGE_CACHE);
  try {
    const response = await fetch(request, { cache: 'no-store' });
    // Only a clean 200 page is kept: maintenance (503) and errors never become the cached page.
    if (response && response.ok && response.status === 200 && response.type === 'basic') {
      cache.put(request, response.clone()).then(() => trimPageCache(cache)).catch(() => {});
    }
    return response;
  } catch {
    const cached = await cache.match(request);
    if (cached) return cached;
    return offlineResponse();
  }
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(STATIC_CACHE);
      await Promise.allSettled(
        SHELL.map((path) => cache.add(new Request(path, { cache: 'reload' })))
      );
      await self.skipWaiting();
    })()
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((key) => key.startsWith('ritro-') && key !== STATIC_CACHE && key !== PAGE_CACHE)
          .map((key) => caches.delete(key))
      );
      await self.clients.claim();
    })()
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  let url;
  try {
    url = new URL(request.url);
  } catch {
    return;
  }

  // API, admin, auth, uploads, other origins: straight to the network, never stored.
  if (isNeverCached(url)) return;
  if (request.headers.has('range')) return;

  if (request.mode === 'navigate') {
    event.respondWith(networkFirstPage(request));
    return;
  }

  if (isStaticAsset(url, request)) {
    event.respondWith(cacheFirstStatic(request));
    return;
  }

  event.respondWith(
    fetch(request).catch(async () => (await caches.match(request)) || offlineResponse())
  );
});
