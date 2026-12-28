/* App-shell cache only. Editing always requires the server (offline sync is
   a future phase). Network-first for navigation so updates are picked up. */

const CACHE = 'lerqio-shell-v1';
const SHELL = [
  '/', '/static/style.css', '/static/app.js', '/manifest.json',
  '/static/icon.svg', '/static/icon-192.png', '/static/icon-512.png',
  '/static/favicon.svg', '/favicon.ico', '/static/apple-touch-icon.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET' || !request.url.startsWith(self.location.origin)) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => caches.match('/'))
    );
    return;
  }

  event.respondWith(
    caches.match(request).then((cached) => cached || fetch(request))
  );
});
