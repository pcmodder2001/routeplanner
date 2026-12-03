/* Field Kit service worker — cache shell + app pages for offline use. */
const VERSION = 'fieldkit-v3';
const SHELL_CACHE = `${VERSION}-shell`;
const PAGE_CACHE = `${VERSION}-pages`;

const SHELL_URLS = [
  '/offline/',
  '/static/css/app.css',
  '/static/manifest.webmanifest',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_URLS)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => !key.startsWith(VERSION)).map((key) => caches.delete(key)))
    ).then(() => self.clients.claim())
  );
});

function isMutablePath(pathname) {
  return (
    pathname.startsWith('/admin/')
    || pathname.startsWith('/health/')
    || pathname === '/sw.js'
    || pathname.startsWith('/pwa/')
    || pathname.endsWith('/save/')
    || pathname.includes('/password/')
    || pathname === '/login/'
    || pathname === '/logout/'
    || pathname === '/register/'
  );
}

function shouldCachePage(pathname) {
  if (isMutablePath(pathname)) return false;
  return (
    pathname === '/'
    || pathname.startsWith('/line-tests/')
    || pathname.startsWith('/phones/')
    || pathname === '/offline/'
  );
}

async function precacheAppPages() {
  let urls = [];
  try {
    const listRes = await fetch('/pwa/precache.json', { credentials: 'same-origin' });
    if (!listRes.ok) return { ok: false, count: 0 };
    const payload = await listRes.json();
    urls = Array.isArray(payload.urls) ? payload.urls : [];
  } catch (err) {
    return { ok: false, count: 0 };
  }

  const cache = await caches.open(PAGE_CACHE);
  let saved = 0;
  // Fetch in small batches so a weak signal does not stall the phone.
  const batchSize = 4;
  for (let i = 0; i < urls.length; i += batchSize) {
    const batch = urls.slice(i, i + batchSize);
    await Promise.all(
      batch.map(async (url) => {
        try {
          const response = await fetch(url, {
            credentials: 'same-origin',
            headers: { 'X-Requested-With': 'FieldKitPrecache' },
          });
          if (response && response.ok) {
            await cache.put(url, response.clone());
            saved += 1;
          }
        } catch (err) {
          // Skip pages that fail; others still save.
        }
      })
    );
  }
  return { ok: true, count: saved };
}

async function networkFirstPage(request) {
  const cache = await caches.open(PAGE_CACHE);
  try {
    const fresh = await fetch(request);
    if (fresh && fresh.ok && request.method === 'GET') {
      const url = new URL(request.url);
      if (shouldCachePage(url.pathname)) {
        cache.put(request, fresh.clone());
      }
    }
    return fresh;
  } catch (err) {
    const cached = await cache.match(request) || await cache.match(new URL(request.url).pathname);
    if (cached) return cached;
    const offline = await caches.match('/offline/');
    if (offline) return offline;
    throw err;
  }
}

async function cacheFirstStatic(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  try {
    const fresh = await fetch(request);
    if (fresh && fresh.ok) {
      const cache = await caches.open(SHELL_CACHE);
      cache.put(request, fresh.clone());
    }
    return fresh;
  } catch (err) {
    return cached || Promise.reject(err);
  }
}

self.addEventListener('message', (event) => {
  if (!event.data || event.data.type !== 'PRECACHE') return;
  event.waitUntil(
    precacheAppPages().then((result) => {
      if (event.ports && event.ports[0]) {
        event.ports[0].postMessage(result);
      }
    })
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (isMutablePath(url.pathname)) return;

  if (request.mode === 'navigate') {
    event.respondWith(networkFirstPage(request));
    return;
  }

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(cacheFirstStatic(request));
  }
});
