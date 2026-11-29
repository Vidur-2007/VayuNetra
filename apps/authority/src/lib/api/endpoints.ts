// Every master §8 route the authority app uses, with TanStack Query keys (`qk`).
// A = data service (VITE_DATA_API), B = intel service (VITE_INTEL_API).
import type {
  Action,
  AirNow,
  Alert,
  Assignment,
  CitizenReport,
  Episode,
  Fire,
  Forecast,
  Hotspot,
  Incident,
  IncidentStatus,
  Investigation,
  ModelMetric,
  Naqi,
  Pollutant,
  PollutionEvent,
  Portfolio,
  Provenance,
  ReplayState,
  Reading,
  Report,
  ScenarioResult,
  SourceCategory,
  SourceStatus,
  Station,
  Verification,
  Ward,
  Weather,
} from '@/contract/types';
import { request, streamUrl } from './client';

// ---------------------------------------------------------------- payload helpers

export interface Health {
  ok: boolean;
  mode: string;
  replay: ReplayState;
  versions: Record<string, string>;
}
export type WardCollection = GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon, Ward>;
export type FeatureKind = 'roads_major' | 'industrial' | 'construction' | 'school' | 'hospital';
export type FeatureCollection = GeoJSON.FeatureCollection<GeoJSON.Geometry, { id: string; kind: FeatureKind; name?: string; source: string }>;
export type GridCollection = GeoJSON.FeatureCollection<GeoJSON.Point, { value: number; provenance: Provenance }>;
export interface WardNaqi {
  ward_id: string;
  naqi: Naqi;
}
/** leaflet-velocity input: [U, V] records. */
export type WindField = { header: Record<string, number | string>; data: number[] }[];
export type IncidentDetail = Incident & { investigation?: Investigation };
export type Objective = Portfolio['objective'];
export interface ActionOverride {
  id: string;
  effect_low?: number;
  effect_high?: number;
  cost_inr?: number;
}

const A = 'data' as const;
const B = 'intel' as const;
/** B: `POST /api/alerts` needs the demo authority role header (B contract notes). */
const AUTHORITY = { 'X-VayuNetra-Role': 'authority' };

export const api = {
  // ---------------- A · Data API (§8.1)
  health: (signal?: AbortSignal) => request<Health>(A, 'GET', '/health', { signal }),
  wards: (signal?: AbortSignal) => request<WardCollection>(A, 'GET', '/meta/wards', { signal }),
  features: (kind: FeatureKind, signal?: AbortSignal) => request<FeatureCollection>(A, 'GET', '/meta/features', { query: { kind }, signal }),
  airNow: (q: { ward_id?: string; lat?: number; lng?: number }, signal?: AbortSignal) => request<AirNow>(A, 'GET', '/air/now', { query: q, signal }),
  stations: (signal?: AbortSignal) => request<Station[]>(A, 'GET', '/air/stations', { signal }),
  series: (q: { station_id: string; pollutant: Pollutant; hours?: number }, signal?: AbortSignal) => request<Reading[]>(A, 'GET', '/air/series', { query: q, signal }),
  grid: (pollutant: Pollutant, signal?: AbortSignal) => request<GridCollection>(A, 'GET', '/air/grid', { query: { pollutant }, signal }),
  airWards: (signal?: AbortSignal) => request<WardNaqi[]>(A, 'GET', '/air/wards', { signal }),
  weatherNow: (q: { lat: number; lng: number }, signal?: AbortSignal) => request<Weather>(A, 'GET', '/weather/now', { query: q, signal }),
  windField: (signal?: AbortSignal) => request<WindField>(A, 'GET', '/weather/wind-field', { signal }),
  fires: (since_h = 24, signal?: AbortSignal) => request<Fire[]>(A, 'GET', '/fires', { query: { since_h }, signal }),
  hotspots: (signal?: AbortSignal) => request<Hotspot[]>(A, 'GET', '/hotspots', { signal }),
  forecast: (q: { kind: 'station' | 'ward'; id: string; pollutant: Pollutant | 'naqi'; explain?: boolean }, signal?: AbortSignal) =>
    request<Forecast>(A, 'GET', '/forecast', { query: q, signal }),
  episodes: (signal?: AbortSignal) => request<Episode[]>(A, 'GET', '/episodes', { signal }),
  eventsRecent: (hours = 24, signal?: AbortSignal) => request<PollutionEvent[]>(A, 'GET', '/events/recent', { query: { hours }, signal }),
  trustMetrics: (signal?: AbortSignal) => request<ModelMetric[]>(A, 'GET', '/trust/metrics', { signal }),
  trustSources: (signal?: AbortSignal) => request<SourceStatus[]>(A, 'GET', '/trust/sources', { signal }),
  replayState: (signal?: AbortSignal) => request<ReplayState>(A, 'GET', '/replay/state', { signal }),
  replayStart: (episode_id: string) => request<ReplayState>(A, 'POST', '/replay/start', { body: { episode_id } }),
  replayStep: (hours: number) => request<ReplayState>(A, 'POST', '/replay/step', { body: { hours } }),
  replayStop: () => request<ReplayState>(A, 'POST', '/replay/stop', { body: {} }),

  // ---------------- B · Intelligence API (§8.2)
  incidents: (status?: IncidentStatus, signal?: AbortSignal) => request<Incident[]>(B, 'GET', '/incidents', { query: { status }, signal }),
  incident: (id: string, signal?: AbortSignal) => request<IncidentDetail>(B, 'GET', `/incidents/${encodeURIComponent(id)}`, { signal }),
  investigate: (id: string) => request<{ investigation_id: string }>(B, 'POST', `/incidents/${encodeURIComponent(id)}/investigate`, { body: {} }),
  approve: (id: string, body: { portfolio_id: string; note: string }) => request<Investigation>(B, 'POST', `/incidents/${encodeURIComponent(id)}/approve`, { body }),
  dismiss: (id: string, reason: string) => request<Incident>(B, 'POST', `/incidents/${encodeURIComponent(id)}/dismiss`, { body: { reason } }),
  assign: (id: string, portfolio_id: string) => request<Assignment[]>(B, 'POST', `/incidents/${encodeURIComponent(id)}/assign`, { body: { portfolio_id } }),
  close: (id: string) => request<Incident>(B, 'POST', `/incidents/${encodeURIComponent(id)}/close`, { body: {} }),
  // Additive B endpoints, live on feat/intel (6cd93fd): no mock fallback in hybrid mode.
  reopen: (id: string) => request<Incident>(B, 'POST', `/incidents/${encodeURIComponent(id)}/reopen`, { body: {}, fallback: false }),
  assignments: (id: string, signal?: AbortSignal) => request<Assignment[]>(B, 'GET', `/incidents/${encodeURIComponent(id)}/assignments`, { signal, fallback: false }),
  reportsForIncident: (incident_id: string, signal?: AbortSignal) => request<CitizenReport[]>(B, 'GET', '/reports', { query: { incident_id }, signal, fallback: false }),
  investigation: (id: string, signal?: AbortSignal) => request<Investigation>(B, 'GET', `/investigations/${encodeURIComponent(id)}`, { signal }),
  actions: (signal?: AbortSignal) => request<Action[]>(B, 'GET', '/mitigation/actions', { signal }),
  /** `reductions` are fractions 0–1 per source; B's additive `action_ids` simulates catalogue actions instead. */
  simulate: (body: { incident_id: string; reductions?: Partial<Record<SourceCategory, number>>; action_ids?: string[] }) => request<ScenarioResult>(B, 'POST', '/mitigation/simulate', { body }),
  /** `actions_override` (B, additive): edited assumptions for this request only; the portfolio id then ends in `_edited`. */
  optimise: (body: { incident_id: string; budget_inr: number; max_lead_time_h: number; objective: Objective; actions_override?: ActionOverride[] }) =>
    request<Portfolio>(B, 'POST', '/mitigation/optimise', { body, fallback: body.actions_override?.length ? false : undefined }),
  verification: (incidentId: string, signal?: AbortSignal) => request<Verification>(B, 'GET', `/verification/${encodeURIComponent(incidentId)}`, { signal }),
  alerts: (q: { ward_id?: string; audience?: Alert['audience'] } = {}, signal?: AbortSignal) => request<Alert[]>(B, 'GET', '/alerts', { query: q, signal }),
  createAlert: (body: { ward_id: string; kind: Alert['kind']; severity: Alert['severity']; message_en: string }) =>
    request<Alert>(B, 'POST', '/alerts', { body, headers: AUTHORITY }),
  reports: (ids: string[], signal?: AbortSignal) => request<CitizenReport[]>(B, 'GET', '/reports', { query: { ids }, signal }),
  briefToday: (signal?: AbortSignal) => request<Report>(B, 'GET', '/brief/today', { signal }),
  intelMetrics: (signal?: AbortSignal) => request<ModelMetric[]>(B, 'GET', '/intel/metrics', { signal }),
};

/** SSE endpoints (consumed by `useEventStream`). */
export const streams = {
  /** A: `pollution_event`, `naqi_updated`, `replay_tick` (named events). */
  data: () => ({ service: A, path: '/stream', url: streamUrl(A, '/stream') }),
  /** B: `incident_opened`, `incident_updated`, `alert_created` (named events). */
  intel: () => ({ service: B, path: '/intel/stream', url: streamUrl(B, '/intel/stream') }),
  /** B: unnamed `AgentStep` messages; resumes with `?after=<seq>`. */
  investigation: (id: string, after?: number) => ({
    service: B,
    path: `/investigations/${id}/stream`,
    url: streamUrl(B, `/investigations/${encodeURIComponent(id)}/stream`, { after }),
  }),
};

export const qk = {
  health: ['health'] as const,
  wards: ['wards'] as const,
  features: (kind: FeatureKind) => ['features', kind] as const,
  airNow: (q: object) => ['air', 'now', q] as const,
  stations: ['air', 'stations'] as const,
  series: (q: object) => ['air', 'series', q] as const,
  grid: (p: Pollutant) => ['air', 'grid', p] as const,
  airWards: ['air', 'wards'] as const,
  weatherNow: (q: object) => ['weather', 'now', q] as const,
  windField: ['weather', 'wind-field'] as const,
  fires: (h: number) => ['fires', h] as const,
  hotspots: ['hotspots'] as const,
  forecast: (q: object) => ['forecast', q] as const,
  episodes: ['episodes'] as const,
  eventsRecent: (h: number) => ['events', h] as const,
  trustMetrics: ['trust', 'metrics'] as const,
  trustSources: ['trust', 'sources'] as const,
  replay: ['replay'] as const,
  incidents: (status?: IncidentStatus) => (status ? (['incidents', status] as const) : (['incidents'] as const)),
  incident: (id: string) => ['incident', id] as const,
  investigation: (id: string) => ['investigation', id] as const,
  actions: ['mitigation', 'actions'] as const,
  verification: (id: string) => ['verification', id] as const,
  alerts: (q: object = {}) => ['alerts', q] as const,
  reports: (ids: string[]) => ['reports', ids] as const,
  incidentReports: (id: string) => ['reports', 'incident', id] as const,
  assignments: (id: string) => ['assignments', id] as const,
  brief: ['brief'] as const,
  intelMetrics: ['intel', 'metrics'] as const,
};
