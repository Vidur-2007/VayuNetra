// Offline shell + last NAQI (D4): the service worker caches the app shell itself (vite.config.ts); this
// caches the last successfully fetched AirNow per ward so My Air still shows a number (marked stale)
// when the network-first `/api/air/now` call fails offline, instead of just an error state.
import type { AirNow } from '@/contract/types';

const KEY = 'vn.lastAirNow';

export function writeLastAirNow(wardId: string, airNow: AirNow) {
  try {
    const all = readAll();
    all[wardId] = airNow;
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    /* storage blocked: offline fallback simply won't be available */
  }
}

export function readLastAirNow(wardId: string): AirNow | null {
  try {
    return readAll()[wardId] ?? null;
  } catch {
    return null;
  }
}

function readAll(): Record<string, AirNow> {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Record<string, AirNow>) : {};
  } catch {
    return {};
  }
}
