const CACHE = 'popo-v3-2-pwa-1';
const ASSETS = ['./', './index.html', './manifest.json', './icon-192.png', './icon-512.png'];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);

  // APIs externas de clima: siempre en vivo, sin envenenar caché
  if (url.hostname.includes('open-meteo.com')) {
    event.respondWith(fetch(event.request));
    return;
  }

  // Mismo origen: network-first para HTML y JSON (datos actualizados)
  if (url.origin === self.location.origin) {
    const isFresh =
      url.pathname.endsWith('/') ||
      url.pathname.endsWith('.html') ||
      url.pathname.endsWith('.json');

    if (isFresh) {
      event.respondWith(
        fetch(event.request)
          .then(resp => {
            if (resp && resp.ok) {
              const copy = resp.clone();
              caches.open(CACHE).then(c => c.put(event.request, copy));
            }
            return resp;
          })
          .catch(() => caches.match(event.request))
      );
      return;
    }

    // Íconos y estáticos: cache-first
    event.respondWith(
      caches.match(event.request).then(cached => cached || fetch(event.request).then(resp => {
        if (resp && resp.ok) {
          const copy = resp.clone();
          caches.open(CACHE).then(c => c.put(event.request, copy));
        }
        return resp;
      }))
    );
    return;
  }

  // Tiles satelitales y DEM: network-first con respaldo en caché
  event.respondWith(
    fetch(event.request)
      .then(resp => {
        if (resp && resp.ok && (
          url.hostname.includes('arcgisonline') ||
          url.hostname.includes('amazonaws.com') ||
          url.hostname.includes('opentopomap')
        )) {
          const copy = resp.clone();
          caches.open(CACHE).then(c => c.put(event.request, copy));
        }
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
