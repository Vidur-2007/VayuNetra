// Serverless deployment (Vercel): the backend has no scheduler, so opening a page nudges it. POST /api/refresh
// answers at once unless the live data is over an hour old; then it re-ingests in that request (server-side; the
// browser does not wait). A long-running backend just answers {"status":"not_serverless"}.
import { API_MODE, DATA_BASE } from './client';

export function nudgeRefresh(): void {
  if (API_MODE === 'mock' || typeof fetch !== 'function') return;
  try {
    void fetch(`${DATA_BASE}/refresh`, { method: 'POST', keepalive: true }).catch(() => undefined);
  } catch {
    // never affects the page
  }
}
