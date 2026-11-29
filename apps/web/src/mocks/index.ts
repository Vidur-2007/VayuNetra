// Mock router: dispatches the (service, method, path+query, body) tuples that lib/api/client.ts sends in
// mock mode, or as a hybrid fallback, to the mock data generators. Mirrors master §8.1 (A) and §8.2 (B).
import type { Service } from '@/lib/api/client';
import { WARDS } from './data/wards';
import { airNowForWard, airNowForLatLng, allWardsNaqi } from './data/airnow';
import { forecastForWard } from './data/forecast';
import { alertsFor } from './data/alerts';
import { createMockReport, getMockReports } from './data/reports';
import type { WardsGeoJSON } from '@/lib/api/endpoints';

export class MockHttpError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function parse(pathWithQuery: string) {
  const url = new URL(pathWithQuery, 'http://mock.local');
  return { path: url.pathname, query: url.searchParams };
}

function wardsGeoJSON(): WardsGeoJSON {
  return {
    type: 'FeatureCollection',
    features: WARDS.map((w) => ({
      type: 'Feature',
      properties: { id: w.id, name: w.name, population: w.population },
      geometry: { type: 'Point', coordinates: w.centroid },
    })),
  };
}

export async function runMock(service: Service, method: string, pathWithQuery: string, body: unknown): Promise<unknown> {
  const { path, query } = parse(pathWithQuery);
  const key = `${service} ${method} ${path}`;

  if (key === 'data GET /meta/wards') return wardsGeoJSON();

  if (key === 'data GET /air/now') {
    const wardId = query.get('ward_id');
    const lat = query.get('lat');
    const lng = query.get('lng');
    if (wardId) return airNowForWard(wardId);
    if (lat && lng) return airNowForLatLng(Number(lat), Number(lng));
    return airNowForWard(WARDS[0].id);
  }

  if (key === 'data GET /air/wards') return allWardsNaqi();

  if (key === 'data GET /forecast') {
    const id = query.get('id') ?? WARDS[0].id;
    return forecastForWard(id);
  }

  if (key === 'data GET /hotspots') return [];
  if (key === 'data GET /episodes') return [];

  if (key === 'intel GET /alerts') {
    return alertsFor(query.get('ward_id') ?? undefined, (query.get('audience') as 'citizen' | 'authority') ?? 'citizen');
  }

  if (key === 'intel POST /push/subscribe') return undefined;

  if (key === 'intel POST /reports') {
    // multipart in real life (master §8.2); the mock accepts the FormData the client always sends.
    if (!(body instanceof FormData)) throw new MockHttpError(400, 'invalid', 'expected multipart/form-data');
    const photo = body.get('photo');
    return createMockReport({
      kind: String(body.get('kind')) as 'burning' | 'dust' | 'smoke' | 'other',
      lat: Number(body.get('lat')),
      lng: Number(body.get('lng')),
      text: body.get('text') ? String(body.get('text')) : undefined,
      lang: String(body.get('lang')) as 'en' | 'hi' | 'te',
      photo_url: photo instanceof Blob ? URL.createObjectURL(photo) : undefined,
    });
  }

  if (key === 'intel GET /reports') {
    const ids = (query.get('ids') ?? '').split(',').filter(Boolean);
    return getMockReports(ids);
  }

  throw new MockHttpError(404, 'not_found', `No mock handler for ${key}`);
}
