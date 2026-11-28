import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { VitePWA } from 'vite-plugin-pwa';

// D · apps/web — standalone Vite app, base '/' (master §4, §4.2).
export default defineConfig({
  base: '/',
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      injectRegister: 'script-defer',
      devOptions: { enabled: false },
      includeAssets: ['favicon.svg'],
      manifest: {
        id: '/',
        name: 'VayuNetra — the eye on the air',
        short_name: 'VayuNetra',
        description: 'Air quality, where it comes from, and what to do about it — for Hyderabad.',
        lang: 'en',
        theme_color: '#F5F3EE',
        background_color: '#F5F3EE',
        display: 'standalone',
        scope: '/',
        start_url: '/app?source=pwa',
        categories: ['weather', 'health', 'utilities'],
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: '/icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
        shortcuts: [
          { name: 'My Air', short_name: 'My Air', url: '/app', icons: [{ src: '/icons/icon-192.png', sizes: '192x192' }] },
          { name: 'Report', short_name: 'Report', url: '/app/report', icons: [{ src: '/icons/icon-192.png', sizes: '192x192' }] },
        ],
      },
      workbox: {
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//],
        globPatterns: ['**/*.{js,css,html,svg,png,webmanifest}'],
        // P0: the 3D hero/orb and chart/map chunks are lazy; don't make every first visit pay for them offline.
        globIgnores: ['**/three-vendor*.js', '**/CityCloud*.js', '**/VoiceOrb*.js', '**/leaflet-vendor*.js'],
        maximumFileSizeToCacheInBytes: 6 * 1024 * 1024,
        cleanupOutdatedCaches: true,
        clientsClaim: true,
        skipWaiting: true,
        runtimeCaching: [
          {
            urlPattern: ({ url }) => url.pathname.startsWith('/api/'),
            handler: 'NetworkFirst',
            options: { cacheName: 'vn-api', networkTimeoutSeconds: 6, expiration: { maxEntries: 200, maxAgeSeconds: 24 * 3600 } },
          },
          {
            urlPattern: ({ request }) => request.destination === 'font',
            handler: 'CacheFirst',
            options: { cacheName: 'vn-fonts', expiration: { maxEntries: 40, maxAgeSeconds: 365 * 24 * 3600 }, cacheableResponse: { statuses: [0, 200] } },
          },
          {
            urlPattern: ({ url }) => /tile\.openstreetmap\.org$/.test(url.hostname),
            handler: 'CacheFirst',
            options: { cacheName: 'vn-tiles', expiration: { maxEntries: 400, maxAgeSeconds: 30 * 24 * 3600 }, cacheableResponse: { statuses: [0, 200] } },
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, 'src'),
    },
  },
  server: { port: 5173 },
  build: {
    chunkSizeWarningLimit: 1200,
  },
});
