import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// Standalone authority app (master §4): served under /authority/ on its own dev port.
export default defineConfig({
  base: '/authority/',
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  // Integration I4: /api -> combined backend (A + B, :8000), so both services are same-origin.
  server: { port: 5174, strictPort: true, host: true, proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } } },
  preview: { port: 4174, strictPort: true },
  build: {
    chunkSizeWarningLimit: 1000,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/leaflet')) return 'leaflet';
          if (id.includes('node_modules/recharts') || id.includes('node_modules/d3-')) return 'charts';
        },
      },
    },
  },
});
