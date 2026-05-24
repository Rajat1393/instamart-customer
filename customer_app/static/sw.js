/* =========================================================
   InstaGrocery Service Worker — sw.js
   ========================================================= */

const CACHE_NAME = 'instagrocery-v1';
const IMAGE_CACHE_NAME = 'instagrocery-images-v1';

// Assets to pre-cache on install
const PRECACHE_URLS = [
  '/',
  '/static/css/app.css',
  '/static/js/app.js',
  '/offline',
];

// ----- Install: pre-cache static assets -----------------
self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.addAll(PRECACHE_URLS);
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

// ----- Activate: clean old caches -----------------------
self.addEventListener('activate', function (event) {
  const validCaches = [CACHE_NAME, IMAGE_CACHE_NAME];
  event.waitUntil(
    caches.keys().then(function (cacheNames) {
      return Promise.all(
        cacheNames
          .filter(function (name) { return !validCaches.includes(name); })
          .map(function (name) { return caches.delete(name); })
      );
    }).then(function () {
      return self.clients.claim();
    })
  );
});

// ----- Fetch: routing strategy --------------------------
self.addEventListener('fetch', function (event) {
  const url = new URL(event.request.url);

  // Only handle same-origin and GET requests
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) {
    return;
  }

  // Product images: stale-while-revalidate
  if (url.pathname.startsWith('/static/uploads/') ||
      url.pathname.match(/\.(png|jpg|jpeg|webp|gif|svg)$/i)) {
    event.respondWith(staleWhileRevalidate(event.request, IMAGE_CACHE_NAME));
    return;
  }

  // Static assets (CSS, JS): cache-first
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(cacheFirst(event.request, CACHE_NAME));
    return;
  }

  // HTML pages: network-first with offline fallback
  if (event.request.headers.get('Accept') &&
      event.request.headers.get('Accept').includes('text/html')) {
    event.respondWith(networkFirstWithOffline(event.request));
    return;
  }

  // Default: network only
  event.respondWith(fetch(event.request));
});

// ----- Strategy: Cache First -----------------------------
function cacheFirst(request, cacheName) {
  return caches.open(cacheName).then(function (cache) {
    return cache.match(request).then(function (cached) {
      if (cached) return cached;
      return fetch(request).then(function (response) {
        if (response.ok) {
          cache.put(request, response.clone());
        }
        return response;
      });
    });
  });
}

// ----- Strategy: Stale While Revalidate ------------------
function staleWhileRevalidate(request, cacheName) {
  return caches.open(cacheName).then(function (cache) {
    return cache.match(request).then(function (cached) {
      const fetchPromise = fetch(request).then(function (response) {
        if (response.ok) {
          cache.put(request, response.clone());
        }
        return response;
      }).catch(function () {
        return cached;
      });
      return cached || fetchPromise;
    });
  });
}

// ----- Strategy: Network First with Offline Fallback -----
function networkFirstWithOffline(request) {
  return fetch(request).then(function (response) {
    // Cache successful HTML responses
    if (response.ok) {
      caches.open(CACHE_NAME).then(function (cache) {
        cache.put(request, response.clone());
      });
    }
    return response;
  }).catch(function () {
    return caches.match(request).then(function (cached) {
      if (cached) return cached;
      // Return offline page as fallback
      return caches.match('/offline').then(function (offlinePage) {
        return offlinePage || new Response(
          '<h1>You are offline</h1><p>Please check your internet connection.</p>',
          { headers: { 'Content-Type': 'text/html' } }
        );
      });
    });
  });
}
