/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_MODE?: 'mock' | 'hybrid' | 'live';
  readonly VITE_DATA_API?: string;
  readonly VITE_INTEL_API?: string;
  readonly VITE_TILE_URL?: string;
}
interface ImportMeta {
  readonly env: ImportMetaEnv;
}

declare module 'leaflet-velocity';
declare module 'leaflet-velocity/dist/leaflet-velocity.css';
