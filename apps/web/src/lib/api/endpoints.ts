// One typed function per route D uses (master §8.1 A, §8.2 B) + the TanStack Query key factory `qk`.
import type { Alert, CitizenReport, Episode, Forecast, Hotspot, Lang, Naqi, AirNow } from '@/contract/types';
import { API_MODE, DATA_BASE, INTEL_BASE, get, post } from './client';
import { streamAssistantAnswer, type AssistantChunk } from '@/mocks/data/assistant';

export type LngLat = [number, number];
/** A's /meta/wards serves real ward boundaries (Polygon/MultiPolygon); the mock fixture uses centroids (Point). */
export type WardGeometry =
  | { type: 'Point'; coordinates: LngLat }
  | { type: 'Polygon'; coordinates: LngLat[][] }
  | { type: 'MultiPolygon'; coordinates: LngLat[][][] };
export interface WardsGeoJSON {
  type: 'FeatureCollection';
  features: { type: 'Feature'; properties: { id: string; name: string; population?: number }; geometry: WardGeometry }[];
}

export interface AirNowQuery {
  lat?: number;
  lng?: number;
  ward_id?: string;
}
export interface ForecastQuery {
  kind: 'ward' | 'station';
  id: string;
  pollutant?: string;
}
export interface AlertsQuery {
  ward_id?: string;
  audience?: 'citizen' | 'authority';
}
export interface CreateReportRequest {
  kind: CitizenReport['kind'];
  lat: number;
  lng: number;
  text?: string;
  lang: Lang;
  consent: boolean;
  photo?: File | Blob;
}

export const api = {
  // A — Data API
  wards: (signal?: AbortSignal) => get<WardsGeoJSON>('data', '/meta/wards', undefined, signal),
  airNow: (q: AirNowQuery, signal?: AbortSignal) => get<AirNow>('data', '/air/now', { ...q }, signal),
  airWards: (signal?: AbortSignal) => get<{ ward_id: string; naqi: Naqi }[]>('data', '/air/wards', undefined, signal),
  forecast: (q: ForecastQuery, signal?: AbortSignal) => get<Forecast>('data', '/forecast', { ...q }, signal),
  hotspots: (signal?: AbortSignal) => get<Hotspot[]>('data', '/hotspots', undefined, signal),
  episodes: (signal?: AbortSignal) => get<Episode[]>('data', '/episodes', undefined, signal),

  // B — Intelligence API
  alerts: (q: AlertsQuery = {}, signal?: AbortSignal) => get<Alert[]>('intel', '/alerts', { ...q }, signal),
  pushSubscribe: (subscription: unknown) => post<void>('intel', '/push/subscribe', subscription),
  // multipart: photo, kind, lat, lng, text, lang, consent (master §8.2).
  createReport: (body: CreateReportRequest) => {
    const fd = new FormData();
    fd.append('kind', body.kind);
    fd.append('lat', String(body.lat));
    fd.append('lng', String(body.lng));
    if (body.text) fd.append('text', body.text);
    fd.append('lang', body.lang);
    fd.append('consent', String(body.consent));
    if (body.photo) fd.append('photo', body.photo, 'report.jpg');
    return post<CitizenReport>('intel', '/reports', fd);
  },
  reports: (ids: string[], signal?: AbortSignal) => get<CitizenReport[]>('intel', '/reports', { ids }, signal),
};

export type Api = typeof api;

/** POST /api/assistant/ask — SSE in hybrid/live, an async generator in mock mode (master §8.2). */
export async function* askAssistant(question: string, lang: Lang, wardId?: string, signal?: AbortSignal): AsyncGenerator<AssistantChunk> {
  if (API_MODE === 'mock') {
    yield* streamAssistantAnswer(lang === 'en' || lang === 'hi' || lang === 'te' ? lang : 'en');
    return;
  }
  try {
    const res = await fetch(`${INTEL_BASE}/assistant/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ question, lang, ward_id: wardId }),
      signal,
    });
    if (!res.ok || !res.body) throw new Error(`assistant/ask ${res.status}`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split('\n\n');
      buf = lines.pop() ?? '';
      for (const line of lines) {
        const data = line.replace(/^data:\s*/, '').trim();
        if (data) yield JSON.parse(data) as AssistantChunk;
      }
    }
  } catch {
    // hybrid fallback: no partial-stream fallback, just hand back the mock answer in full.
    yield* streamAssistantAnswer(lang === 'en' || lang === 'hi' || lang === 'te' ? lang : 'en');
  }
}

export const DATA_API_BASE = DATA_BASE;
export const INTEL_API_BASE = INTEL_BASE;

// ---------------------------------------------------------------- query keys

export const qk = {
  all: ['vn'] as const,
  wards: ['vn', 'wards'] as const,
  airNow: (q: AirNowQuery) => ['vn', 'air-now', q] as const,
  airWards: ['vn', 'air-wards'] as const,
  forecast: (q: ForecastQuery) => ['vn', 'forecast', q] as const,
  hotspots: ['vn', 'hotspots'] as const,
  episodes: ['vn', 'episodes'] as const,
  alerts: (q: AlertsQuery = {}) => ['vn', 'alerts', q] as const,
  reports: (ids: string[]) => ['vn', 'reports', ids] as const,
};
