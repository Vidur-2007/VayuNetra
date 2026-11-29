// Mock backend for VITE_API_MODE=mock (and hybrid fallback). Answers every master §8 route C uses with
// contract-shaped data from Part A / Part B fixtures. Errors follow `ApiError` codes from A's and B's notes.
import type {
  Action,
  AirNow,
  Assignment,
  Episode,
  Fire,
  Forecast,
  Hotspot,
  Incident,
  ModelMetric,
  Portfolio,
  PollutionEvent,
  Reading,
  ScenarioResult,
  SourceCategory,
  SourceStatus,
  Station,
  Verification,
  Weather,
} from '@/contract/types';
import type { Query, Service } from '@/lib/api/client';
import { DEMO_INCIDENT_ID, db, fixture, openDemoIncident, publish, recording, setIncident } from './db';
import { emptyLike, mockFlags } from './flags';

export class MockHttpError extends Error {
  status: number;
  code: string;
  detail?: unknown;
  constructor(status: number, code: string, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}
const notFound = (what: string) => new MockHttpError(404, 'not_found', `${what} not found`);

type Handler = (p: { params: string[]; query: Query; body: Record<string, unknown> }) => Promise<unknown> | unknown;
interface Route {
  service: Service;
  method: 'GET' | 'POST';
  re: RegExp;
  handler: Handler;
}
const routes: Route[] = [];
const on = (service: Service, method: 'GET' | 'POST', pattern: string, handler: Handler) =>
  routes.push({ service, method, re: new RegExp(`^${pattern.replace(/:\w+/g, '([^/]+)')}$`), handler });

const str = (v: unknown) => (v === undefined || v === null ? undefined : String(v));

// ================================================================ A · Data API

on('data', 'GET', '/health', async () => {
  const s = await db();
  return { ok: true, mode: 'mock', replay: s.replay, versions: { api: 'mock', contract: '§7.3', fixtures: 'A+B fixtures' } };
});
on('data', 'GET', '/meta/wards', () => fixture('a_wards'));
on('data', 'GET', '/meta/features', ({ query }) => {
  const kind = str(query.kind);
  if (!kind || !['roads_major', 'industrial', 'construction', 'school', 'hospital'].includes(kind))
    throw new MockHttpError(422, 'validation_error', 'kind is required');
  return fixture(`a_features_${kind}`);
});
on('data', 'GET', '/air/now', async ({ query }) => {
  const all = await fixture<AirNow[]>('a_air_now');
  const wardId = str(query.ward_id);
  if (wardId) return all.find((a) => a.place.ward_id === wardId) ?? Promise.reject(notFound('ward'));
  const lat = Number(query.lat);
  const lng = Number(query.lng);
  if (Number.isNaN(lat) || Number.isNaN(lng)) throw new MockHttpError(422, 'validation_error', 'ward_id or lat/lng required');
  const d = (a: AirNow) => (a.place.lat - lat) ** 2 + (a.place.lng - lng) ** 2;
  return [...all].sort((x, y) => d(x) - d(y))[0];
});
on('data', 'GET', '/air/stations', () => fixture<Station[]>('a_stations'));
on('data', 'GET', '/air/series', async ({ query }) => {
  const series = await fixture<Record<string, Record<string, Reading[]>>>('a_series');
  const st = series[str(query.station_id) ?? ''];
  if (!st) throw notFound('station');
  const rows = st[str(query.pollutant) ?? 'pm25'] ?? [];
  const hours = Math.min(720, Math.max(1, Number(query.hours ?? 24)));
  return rows.slice(-hours);
});
on('data', 'GET', '/air/grid', async ({ query }) => {
  const grid = await fixture<Record<string, unknown>>('a_grid');
  return grid[str(query.pollutant) ?? 'pm25'] ?? { type: 'FeatureCollection', features: [] };
});
on('data', 'GET', '/air/wards', () => fixture('a_air_wards'));
on('data', 'GET', '/weather/now', () => fixture<Weather>('a_weather_now'));
on('data', 'GET', '/weather/wind-field', () => fixture('a_wind_field'));
on('data', 'GET', '/fires', () => fixture<Fire[]>('a_fires'));
on('data', 'GET', '/hotspots', () => fixture<Hotspot[]>('a_hotspots'));
on('data', 'GET', '/forecast', async ({ query }) => {
  const pollutant = str(query.pollutant) ?? 'pm25';
  if (!['pm25', 'pm10', 'naqi'].includes(pollutant))
    throw new MockHttpError(404, 'not_found', `no forecast model for ${pollutant}`, { available: ['pm25', 'pm10', 'naqi'] });
  const kind = (str(query.kind) ?? 'ward') as 'ward' | 'station';
  const id = str(query.id) ?? '';
  // The Diwali ward gets the investigation's episode forecast; everything else the retargeted A template.
  if (kind === 'ward' && id === 'W-KKP-01' && pollutant !== 'pm10') {
    const s = await db();
    const f = s.full.get('inv_diwali_kkp')?.forecast;
    if (f) return withObserved(pollutant === 'naqi' ? toNaqiForecast(f) : f, s.replay.clock);
  }
  const all = await fixture<Forecast[]>('a_forecasts');
  const tpl = all.find((f) => f.pollutant === pollutant) ?? all[0];
  const out: Forecast = { ...tpl, target: { kind, id }, pollutant: pollutant as Forecast['pollutant'] };
  if (query.explain !== 'true' && query.explain !== true) delete out.drivers;
  return out;
});
on('data', 'GET', '/episodes', async () => {
  const s = await db();
  const eps = await fixture<Episode[]>('a_episodes');
  const diwali = s.full.get('inv_diwali_kkp')?.episode;
  return diwali ? [diwali, ...eps.filter((e) => e.ward_id !== diwali.ward_id)] : eps;
});
on('data', 'GET', '/events/recent', async () => {
  const s = await db();
  const evs = await fixture<PollutionEvent[]>('a_events');
  return s.demoOpened ? [s.event, ...evs] : evs;
});
on('data', 'GET', '/trust/metrics', () => fixture<ModelMetric[]>('a_metrics'));
on('data', 'GET', '/trust/sources', () => fixture<SourceStatus[]>('a_sources'));
on('data', 'GET', '/replay/state', async () => (await db()).replay);
on('data', 'POST', '/replay/start', async ({ body }) => {
  const s = await db();
  s.replay = { active: true, episode_id: str(body.episode_id) ?? 'diwali_2025', clock: s.replay.clock, step_h: 1 };
  return s.replay;
});
on('data', 'POST', '/replay/step', async ({ body }) => {
  const s = await db();
  if (!s.replay.active) throw new MockHttpError(409, 'replay_inactive', 'start a replay first');
  const t = Date.parse(s.replay.clock ?? '2025-10-20T16:30:00Z') + Number(body.hours ?? 1) * 3_600_000;
  s.replay = { ...s.replay, clock: new Date(t).toISOString().replace('.000', '') };
  publish('data', 'replay_tick', s.replay);
  return s.replay;
});
on('data', 'POST', '/replay/stop', async () => {
  const s = await db();
  s.replay = { active: false };
  return s.replay;
});

// ================================================================ B · Intelligence API

const findIncident = async (id: string) => {
  const s = await db();
  if (id === DEMO_INCIDENT_ID && !s.demoOpened) await openDemoIncident();
  const inc = s.incidents.find((i) => i.id === id);
  if (!inc) throw notFound('incident');
  return { s, inc };
};
const OPEN: Incident['status'][] = ['detected', 'investigating', 'awaiting_approval', 'action_assigned', 'verifying'];

on('intel', 'GET', '/incidents', async ({ query }) => {
  const s = await db();
  const status = str(query.status);
  return status ? s.incidents.filter((i) => i.status === status) : s.incidents;
});
on('intel', 'GET', '/incidents/:id', async ({ params }) => {
  const { s, inc } = await findIncident(params[0]);
  const run = inc.investigation_id ? s.runs.get(inc.investigation_id) : undefined;
  const investigation = run?.view(s);
  return investigation ? { ...inc, investigation } : inc;
});
on('intel', 'POST', '/incidents/:id/investigate', async ({ params }) => {
  const { s, inc } = await findIncident(params[0]);
  if (!inc.investigation_id) throw new MockHttpError(409, 'incident_not_open', 'no recorded investigation for this incident');
  s.runs.get(inc.investigation_id)?.start(s);
  return { investigation_id: inc.investigation_id };
});
on('intel', 'POST', '/incidents/:id/approve', async ({ params, body }) => {
  const { s, inc } = await findIncident(params[0]);
  if (inc.status !== 'awaiting_approval') throw new MockHttpError(409, 'not_awaiting_approval', 'incident is not awaiting approval');
  const run = s.runs.get(inc.investigation_id!)!;
  const pf = s.full.get(run.id)?.portfolios?.find((p) => p.id === body.portfolio_id);
  if (!pf) throw notFound('portfolio');
  run.approvedPortfolio = pf.id;
  run.report = { ...s.reportTemplate, incident_id: inc.id };
  s.assignments = [...s.assignments.filter((a) => a.incident_id !== inc.id), ...assignmentsFor(inc.id, pf, await fixture<Action[]>('b_actions'))];
  run.extend(s, await recording('reporter'));
  return run.view(s);
});
on('intel', 'POST', '/incidents/:id/dismiss', async ({ params }) => {
  const { s, inc } = await findIncident(params[0]);
  if (inc.status === 'dismissed') throw new MockHttpError(409, 'already_dismissed', 'already dismissed');
  if (inc.status === 'closed') throw new MockHttpError(409, 'already_closed', 'already closed');
  return setIncident(s, inc.id, { status: 'dismissed' });
});
on('intel', 'POST', '/incidents/:id/assign', async ({ params, body }) => {
  const { s, inc } = await findIncident(params[0]);
  const pf = s.full.get(inc.investigation_id ?? '')?.portfolios?.find((p) => p.id === body.portfolio_id);
  if (!pf) throw notFound('portfolio');
  const created = assignmentsFor(inc.id, pf, await fixture<Action[]>('b_actions'));
  s.assignments = [...s.assignments.filter((a) => a.incident_id !== inc.id), ...created];
  return created;
});
on('intel', 'POST', '/incidents/:id/close', async ({ params }) => {
  const { s, inc } = await findIncident(params[0]);
  if (!OPEN.includes(inc.status)) throw new MockHttpError(409, 'incident_not_open', 'incident is not open');
  return setIncident(s, inc.id, { status: 'closed' });
});
on('intel', 'GET', '/investigations/:id', async ({ params }) => {
  const s = await db();
  if (params[0] === 'inv_diwali_kkp' && !s.demoOpened) await openDemoIncident();
  const v = s.runs.get(params[0])?.view(s);
  if (!v) throw notFound('investigation');
  return v;
});
on('intel', 'GET', '/mitigation/actions', () => fixture<Action[]>('b_actions'));
on('intel', 'POST', '/mitigation/simulate', async ({ body }) => {
  const base = await fixture<ScenarioResult>('b_scenario');
  // Scale the recorded scenario by the requested mean reduction so sliders visibly move the outcome.
  const red = Object.values((body.reductions ?? {}) as Partial<Record<SourceCategory, number>>);
  const mean = red.length ? red.reduce((a, b) => a + Number(b), 0) / red.length : 0;
  const k = Math.max(0, Math.min(2, mean / 0.2));
  return {
    ...base,
    immediate: { low: round1(base.immediate.low * k), high: round1(base.immediate.high * k) },
    per_action: base.per_action.map((p) => ({ ...p, low: round1(p.low * k), high: round1(p.high * k) })),
  };
});
on('intel', 'POST', '/mitigation/optimise', async ({ body }) => optimise(body));
on('intel', 'GET', '/verification/:id', async ({ params }) => {
  const v = (await fixture<Verification[]>('b_verifications')).find((x) => x.incident_id === params[0]);
  if (!v) throw new MockHttpError(404, 'no_verification', 'no post-action data yet');
  return v;
});
on('intel', 'GET', '/alerts', async ({ query }) => {
  const s = await db();
  return s.alerts.filter((a) => (!query.ward_id || a.ward_id === query.ward_id) && (!query.audience || a.audience === query.audience));
});
on('intel', 'POST', '/alerts', async ({ body }) => {
  const s = await db();
  const en = str(body.message_en) ?? '';
  if (!en.trim()) throw new MockHttpError(422, 'validation_error', 'message_en is required');
  const alert = {
    id: `al_mock_${Date.now()}`,
    audience: 'citizen' as const,
    ward_id: str(body.ward_id) ?? '',
    kind: (str(body.kind) ?? 'episode') as 'episode',
    severity: (str(body.severity) ?? 'warning') as 'warning',
    // Mock translation marker: B translates for real (§8.2).
    message: { en, hi: `[hi] ${en}`, te: `[te] ${en}` },
    created_at: new Date().toISOString(),
  };
  s.alerts.unshift(alert);
  publish('intel', 'alert_created', alert);
  return alert;
});
on('intel', 'GET', '/reports', async ({ query }) => {
  const s = await db();
  const ids = str(query.ids)?.split(',').filter(Boolean);
  return ids?.length ? s.reports.filter((r) => ids.includes(r.id) || (r.incident_id && ids.includes(r.incident_id))) : s.reports;
});
on('intel', 'GET', '/brief/today', () => fixture('b_brief'));
on('intel', 'GET', '/intel/metrics', () => fixture<ModelMetric[]>('b_intel_metrics'));

// ================================================================ helpers

const round1 = (n: number) => Math.round(n * 10) / 10;

// MOCK ONLY: A's engine computes NAQI. The mock converts B's Diwali PM2.5 forecast with the CPCB PM2.5
// sub-index so the NAQI view of the demo ward is consistent with its PM2.5 view.
const PM25_BP: [number, number, number, number][] = [
  [0, 30, 0, 50],
  [30, 60, 50, 100],
  [60, 90, 100, 200],
  [90, 120, 200, 300],
  [120, 250, 300, 400],
  [250, 380, 400, 500],
];
const pm25SubIndex = (c: number) => {
  const b = PM25_BP.find(([, hi]) => c <= hi) ?? PM25_BP[PM25_BP.length - 1];
  return Math.round(Math.min(500, b[2] + ((c - b[0]) * (b[3] - b[2])) / (b[1] - b[0])));
};
function toNaqiForecast(f: Forecast): Forecast {
  const cv = (v?: number) => (v === undefined ? undefined : pm25SubIndex(v));
  return {
    ...f,
    pollutant: 'naqi',
    points: f.points.map((p) => ({ ...p, p10: cv(p.p10)!, p50: cv(p.p50)!, p90: cv(p.p90)!, cams: cv(p.cams), persistence: cv(p.persistence), observed: cv(p.observed) })),
  };
}
/** MOCK ONLY: in replay, hours the replay clock has passed get an "observed" value near p50. */
function withObserved(f: Forecast, clock?: string): Forecast {
  const now = clock ? Date.parse(clock) : 0;
  return {
    ...f,
    points: f.points.map((p, i) => (Date.parse(p.valid_at) <= now && p.observed === undefined ? { ...p, observed: round1(p.p50 * (1 + 0.07 * Math.sin(i * 1.7))) } : p)),
  };
}

function assignmentsFor(incidentId: string, pf: Portfolio, actions: Action[]): Assignment[] {
  const now = Date.now();
  return pf.actions.map((aid, i) => {
    const a = actions.find((x) => x.id === aid);
    return {
      id: `asg_${incidentId}_${i + 1}`,
      incident_id: incidentId,
      action_id: aid,
      department: a?.department ?? 'GHMC',
      deadline: new Date(now + Math.max(1, a?.lead_time_h ?? 2) * 3_600_000).toISOString().replace(/\.\d+Z$/, 'Z'),
      status: 'pending',
    };
  });
}

/** Mock optimiser: greedy by mid-effect per rupee under budget and lead time, priced on the recorded scenario. */
async function optimise(body: Record<string, unknown>): Promise<Portfolio> {
  const s = await db();
  const incidentId = str(body.incident_id) ?? DEMO_INCIDENT_ID;
  const budget = Number(body.budget_inr ?? 300000);
  const maxLead = Number(body.max_lead_time_h ?? 24);
  const objective = (str(body.objective) ?? 'reduction') as Portfolio['objective'];
  const inc = s.incidents.find((i) => i.id === incidentId);
  const recorded = s.full.get(inc?.investigation_id ?? 'inv_diwali_kkp')?.portfolios ?? [];
  const exact = recorded.find((p) => p.budget_inr === budget && p.objective === objective);
  if (exact) return exact;
  const actions = (await fixture<Action[]>('b_actions')).filter((a) => a.lead_time_h <= maxLead);
  const mid = (a: Action) => (a.effect_low + a.effect_high) / 2;
  const ranked = [...actions].sort((a, b) => mid(b) / b.cost_inr - mid(a) / a.cost_inr);
  const chosen: Action[] = [];
  let cost = 0;
  for (const a of ranked)
    if (cost + a.cost_inr <= budget) {
      chosen.push(a);
      cost += a.cost_inr;
    }
  if (!chosen.length) throw new MockHttpError(422, 'infeasible', 'no action fits this budget and lead time');
  const tpl = recorded[0];
  const scale = chosen.reduce((t, a) => t + mid(a), 0) / Math.max(0.01, (tpl?.actions ?? []).reduce((t, id) => t + mid(actions.find((x) => x.id === id) ?? chosen[0]), 0));
  const baseline = tpl?.scenario.baseline_pm25 ?? 196;
  const scenario: ScenarioResult = tpl
    ? {
        ...tpl.scenario,
        immediate: { low: round1(tpl.scenario.immediate.low * scale), high: round1(tpl.scenario.immediate.high * scale) },
        per_action: chosen.map((a) => ({ action_id: a.id, low: round1(baseline * a.effect_low * 0.4), high: round1(baseline * a.effect_high * 0.4) })),
      }
    : { baseline_pm25: baseline, immediate: { low: 0, high: 0 }, forecast_impact: [], naqi_after: { low: 0, high: 0 }, per_action: [], assumptions: [] };
  const greedyMid = round1((scenario.immediate.low + scenario.immediate.high) / 2);
  return {
    id: `pf_mock_${budget}_${objective}`,
    incident_id: incidentId,
    budget_inr: budget,
    objective,
    actions: chosen.map((a) => a.id),
    total_cost_inr: cost,
    scenario,
    method: 'greedy',
    greedy_comparison: { actions: chosen.map((a) => a.id), reduction_mid: greedyMid },
  };
}

// ================================================================ entry

export async function runMock(service: Service, method: string, path: string, query: Query, body: unknown): Promise<unknown> {
  for (const r of routes) {
    if (r.service !== service || r.method !== method) continue;
    const m = r.re.exec(path);
    if (!m) continue;
    if (mockFlags.failsFor(path)) throw new MockHttpError(500, 'internal_error', `Injected failure for ${path} (vn.mock.fail)`);
    const out = await r.handler({ params: m.slice(1).map(decodeURIComponent), query, body: (body ?? {}) as Record<string, unknown> });
    // Always a copy: mock state is mutated in place, and the query cache must never share its references.
    return structuredClone(mockFlags.emptyFor(path) ? emptyLike(out) : out);
  }
  throw new MockHttpError(404, 'not_found', `mock has no route ${method} ${service}:${path}`);
}

export { mockFlags } from './flags';
