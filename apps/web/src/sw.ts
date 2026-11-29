// Custom service worker (D4): adds push + notificationclick handling on top of the same
// precache/runtime-cache behaviour vite-plugin-pwa's generateSW strategy used to generate alone.
/// <reference lib="webworker" />
import { clientsClaim } from 'workbox-core';
import { precacheAndRoute, cleanupOutdatedCaches } from 'workbox-precaching';
import { registerRoute } from 'workbox-routing';
import { NetworkFirst, CacheFirst } from 'workbox-strategies';
import { ExpirationPlugin } from 'workbox-expiration';

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: Array<{ url: string; revision: string | null }> };

self.skipWaiting();
clientsClaim();
cleanupOutdatedCaches();
precacheAndRoute(self.__WB_MANIFEST);

// App shell: every navigation falls back to index.html offline (never /api/*).
registerRoute(
  ({ request, url }) => request.mode === 'navigate' && !url.pathname.startsWith('/api/'),
  new NetworkFirst({ cacheName: 'vn-app-shell' }),
);
registerRoute(
  ({ url }) => url.pathname.startsWith('/api/'),
  new NetworkFirst({ cacheName: 'vn-api', networkTimeoutSeconds: 6, plugins: [new ExpirationPlugin({ maxEntries: 200, maxAgeSeconds: 24 * 3600 })] }),
);
registerRoute(
  ({ request }) => request.destination === 'font',
  new CacheFirst({ cacheName: 'vn-fonts', plugins: [new ExpirationPlugin({ maxEntries: 40, maxAgeSeconds: 365 * 24 * 3600 })] }),
);
registerRoute(
  ({ url }) => /tile\.openstreetmap\.org$/.test(url.hostname),
  new CacheFirst({ cacheName: 'vn-tiles', plugins: [new ExpirationPlugin({ maxEntries: 400, maxAgeSeconds: 30 * 24 * 3600 })] }),
);

// Web Push (D4, master §8.2 POST /api/push/subscribe). B's payload shape isn't specified yet, so
// this degrades gracefully: valid JSON with title/body shows that; anything else shows a generic
// VayuNetra alert rather than dropping the push silently.
interface PushPayload {
  title?: string;
  body?: string;
  url?: string;
  tag?: string;
}

self.addEventListener('push', (event) => {
  let payload: PushPayload = {};
  try {
    if (event.data) payload = event.data.json() as PushPayload;
  } catch {
    payload = { body: event.data?.text() };
  }
  const title = payload.title ?? 'VayuNetra alert';
  event.waitUntil(
    self.registration.showNotification(title, {
      body: payload.body ?? 'Air quality has changed near you.',
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      tag: payload.tag ?? 'vn-alert',
      data: { url: payload.url ?? '/app' },
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data as { url?: string } | undefined)?.url ?? '/app';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      const existing = clients.find((c) => c.url.includes(url));
      if (existing) return existing.focus();
      return self.clients.openWindow(url);
    }),
  );
});
