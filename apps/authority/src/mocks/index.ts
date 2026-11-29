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
on('data', 'GET', '/meta/wards', async () => {
  // MOCK ONLY: A's wards carry no population yet (optional in §7.3). A stable made-up figure per ward lets the
  // exposure overlay work in mock mode; contract notes ask A to fill Ward.population.
  const fc = await fixture<{ features: { properties: { id: string; population?: number } }[] }>('a_wards');
  for (const f of fc.features) {
    const h = [...f.properties.id].reduce((t, c) => t * 31 + c.charCodeAt(0), 7) >>> 0;
    f.properties.population ??= 60_000 + (h % 140) * 1_000;
  }
  return fc;
});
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
on('data', 'GET', '/hotspots', async () => {
  // MOCK ONLY: in replay, hotspots drift downwind (north-east) as the clock advances, so movement is visible.
  const s = await db();
  const hs = await fixture<Hotspot[]>('a_hotspots');
  const hours = s.replay.active && s.replay.clock ? Math.max(0, (Date.parse(s.replay.clock) - Date.parse('2025-10-20T16:30:00Z')) / 3_600_000) : 0;
  const dLng = hours * 0.004;
  const dLat = hours * 0.002;
  const move = (c: number[]) => [round5(c[0] + dLng), round5(c[1] + dLat)];
  return hs.map((h) => ({ ...h, centroid: move(h.centroid) as [number, number], polygon: { ...h.polygon, coordinates: h.polygon.coordinates.map((ring) => ring.map(move)) } }));
});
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
  const episodeId = str(body.episode_id) ?? 'diwali_2025';
  const eps = await fixture<{ id: string; start_at: string }[]>('a_replay_episodes');
  const ep = eps.find((e) => e.id === episodeId);
  if (!ep) throw new MockHttpError(404, 'not_found', `unknown episode ${episodeId}`);
  // Diwali starts at the detection hour so the demo incident lines up; others at their window start.
  s.replay = { active: true, episode_id: episodeId, clock: episodeId === 'diwali_2025' ? '2025-10-20T16:30:00Z' : ep.start_at, step_h: 1 };
  publish('data', 'replay_tick', s.replay);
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
  publish('data', 'replay_tick', s.replay);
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
  // MOCK ONLY: closing an acted-on incident produces a verification from the Bhogi template, retargeted.
  if (!s.verifications.some((v) => v.incident_id === inc.id) && inc.status !== 'detected' && inc.status !== 'investigating') {
    const tpl = s.verifications.find((v) => v.incident_id === 'inc_bhogi_mkg');
    if (tpl) {
      const shift = Date.parse(inc.detected_at) - Date.parse(tpl.after[0]?.valid_at ?? inc.detected_at);
      const move = (p: Verification['before'][number]) => ({ ...p, valid_at: new Date(Date.parse(p.valid_at) + shift).toISOString().replace('.000', '') });
      s.verifications.push({
        ...tpl,
        incident_id: inc.id,
        treated_ward: inc.ward_id,
        control_ward: 'W-KKP-03',
        before: tpl.before.map(move),
        after: tpl.after.map(move),
        warnings: ['Post-action data come from the replay, not live readings.', 'Mock verification built from the Bhogi template (authority app mocks only).'],
        provenance: { ...tpl.provenance, generated_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z'), provider: 'mock:vayunetra-verification' },
      });
    }
  }
  return setIncident(s, inc.id, { status: 'closed' });
});
// B's additive endpoints (feat/intel 6cd93fd), mirrored for mock mode: reopen, read assignments.
on('intel', 'POST', '/incidents/:id/reopen', async ({ params }) => {
  const { s, inc } = await findIncident(params[0]);
  if (inc.status !== 'closed' && inc.status !== 'dismissed') throw new MockHttpError(409, 'not_closed', 'incident is not closed or dismissed');
  // Like B: back to the furthest stage its work reached.
  const status = s.verifications.some((v) => v.incident_id === inc.id)
    ? 'verifying'
    : s.assignments.some((a) => a.incident_id === inc.id)
      ? 'action_assigned'
      : inc.investigation_id
        ? 'awaiting_approval'
        : 'detected';
  return setIncident(s, inc.id, { status });
});
on('intel', 'GET', '/incidents/:id/assignments', async ({ params }) => {
  const { s, inc } = await findIncident(params[0]);
  return s.assignments.filter((a) => a.incident_id === inc.id);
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
  const s = await db();
  const incidentId = str(body.incident_id) ?? DEMO_INCIDENT_ID;
  const actions = await fixture<Action[]>('b_actions');
  const ids = Array.isArray(body.action_ids) ? (body.action_ids as string[]) : null;
  if (ids) return scenarioFor(s, incidentId, actions.filter((a) => ids.includes(a.id)));
  const red = (body.reductions ?? {}) as Record<string, number>;
  for (const v of Object.values(red)) if (!(Number(v) >= 0 && Number(v) <= 1)) throw new MockHttpError(422, 'validation_error', 'reductions are fractions 0–1');
  return scenarioFor(s, incidentId, [], red);
});
on('intel', 'POST', '/mitigation/optimise', async ({ body }) => optimise(body));
on('intel', 'GET', '/verification/:id', async ({ params }) => {
  const s = await db();
  const v = s.verifications.find((x) => x.incident_id === params[0]);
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
  const incidentId = str(query.incident_id);
  if (incidentId) return s.reports.filter((r) => r.incident_id === incidentId);
  return ids?.length ? s.reports.filter((r) => ids.includes(r.id) || (r.incident_id && ids.includes(r.incident_id))) : s.reports;
});
on('intel', 'GET', '/brief/today', () => fixture('b_brief'));
on('intel', 'GET', '/intel/metrics', () => fixture<ModelMetric[]>('b_intel_metrics'));

// ================================================================ helpers

const round1 = (n: number) => Math.round(n * 10) / 10;
const round5 = (n: number) => Math.round(n * 1e5) / 1e5;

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

/**
 * MOCK scenario engine (B's engine is the real one): reduction per source = 1 − Π(1 − effect) over the chosen
 * actions targeting it (or the given fractions), weighted by the hypotheses' contribution ranges.
 */
function scenarioFor(s: Awaited<ReturnType<typeof db>>, incidentId: string, chosen: Action[], fractions?: Record<string, number>): ScenarioResult {
  const inc = s.incidents.find((i) => i.id === incidentId);
  const inv = s.full.get(inc?.investigation_id ?? 'inv_diwali_kkp');
  const hyps = inv?.hypotheses ?? [];
  const baseline = inc?.peak_value ? Math.round(inc.peak_value * 0.875) : 196;
  const reduction = (src: string, which: 'effect_low' | 'effect_high') =>
    fractions ? Number(fractions[src] ?? 0) : 1 - chosen.filter((a) => a.targets.includes(src as SourceCategory)).reduce((k, a) => k * (1 - a[which]), 1);
  const share = (which: 'low' | 'high') =>
    hyps.reduce((t, h) => t + ((which === 'low' ? h.contribution_low : h.contribution_high) / 100) * reduction(h.source, which === 'low' ? 'effect_low' : 'effect_high'), 0);
  const lo = Math.min(1, share('low'));
  const hi = Math.min(1, share('high'));
  const per = chosen.map((a) => {
    const part = (w: 'low' | 'high') => hyps.filter((h) => a.targets.includes(h.source)).reduce((t, h) => t + ((w === 'low' ? h.contribution_low : h.contribution_high) / 100) * (w === 'low' ? a.effect_low : a.effect_high), 0);
    return { action_id: a.id, low: round1(baseline * part('low')), high: round1(baseline * part('high')) };
  });
  const maxLead = chosen.reduce((m, a) => Math.max(m, a.lead_time_h), 0);
  return {
    baseline_pm25: baseline,
    immediate: { low: round1(baseline * lo), high: round1(baseline * hi) },
    forecast_impact: (inv?.forecast?.points ?? []).map((p) => {
      const on = p.horizon_h >= maxLead;
      const fl = on ? lo : 0;
      const fh = on ? hi : 0;
      return { valid_at: p.valid_at, horizon_h: p.horizon_h, p10: round1(p.p10 * (1 - fh)), p50: round1(p.p50 * (1 - (fl + fh) / 2)), p90: round1(p.p90 * (1 - fl)) };
    }),
    naqi_after: { low: pm25SubIndex(baseline * (1 - hi)), high: pm25SubIndex(baseline * (1 - lo)) },
    per_action: per,
    assumptions: [
      'Effects and costs are assumptions from the action catalogue (is_assumption=true).',
      'Contribution ranges come from the evidence-weighted attribution, not measured apportionment.',
      "Forecast impact applies the reduction after each action's lead time.",
      'Computed by the authority app\'s mock engine; Part B computes the real scenario.',
    ],
  };
}

/** Mock optimiser: greedy by mid reduction per rupee (exposure objective also favours short lead times). */
async function optimise(body: Record<string, unknown>): Promise<Portfolio> {
  const s = await db();
  const incidentId = str(body.incident_id) ?? DEMO_INCIDENT_ID;
  const budget = Number(body.budget_inr ?? 300000);
  const maxLead = Number(body.max_lead_time_h ?? 24);
  const objective = (str(body.objective) ?? 'reduction') as Portfolio['objective'];
  if (!(budget > 0)) throw new MockHttpError(422, 'validation_error', 'budget_inr must be positive');
  const inc = s.incidents.find((i) => i.id === incidentId);
  const inv = s.full.get(inc?.investigation_id ?? 'inv_diwali_kkp');
  if (!inv) throw notFound('investigation');
  // B's actions_override: edits apply to this request only; unknown ids or low > high → 422.
  const overrides = (Array.isArray(body.actions_override) ? body.actions_override : []) as { id: string; effect_low?: number; effect_high?: number; cost_inr?: number }[];
  const base = await fixture<Action[]>('b_actions');
  for (const o of overrides) {
    const a = base.find((x) => x.id === o.id);
    if (!a) throw new MockHttpError(422, 'validation_error', `unknown action ${o.id}`);
    if ((o.effect_low ?? a.effect_low) > (o.effect_high ?? a.effect_high)) throw new MockHttpError(422, 'validation_error', `effect_low > effect_high for ${o.id}`);
  }
  const catalogue = base.map((a) => ({ ...a, ...overrides.find((o) => o.id === a.id), id: a.id }));
  // The recorded LP portfolios (with greedy comparison) answer their own budgets exactly.
  const exact = inv.portfolios?.find((p) => p.budget_inr === budget && p.objective === objective && p.method === 'lp' && p.id.startsWith('pf_diwali'));
  if (!overrides.length && exact && maxLead >= Math.max(...exact.actions.map((id) => catalogue.find((a) => a.id === id)?.lead_time_h ?? 0))) return exact;
  const pool = catalogue.filter((a) => a.lead_time_h <= maxLead && a.cost_inr <= budget);
  const chosen: Action[] = [];
  let cost = 0;
  const mid = (sc: ScenarioResult) => (sc.immediate.low + sc.immediate.high) / 2;
  for (;;) {
    const base = mid(scenarioFor(s, incidentId, chosen));
    let best: { a: Action; score: number } | null = null;
    for (const a of pool) {
      if (chosen.includes(a) || cost + a.cost_inr > budget) continue;
      const gain = mid(scenarioFor(s, incidentId, [...chosen, a])) - base;
      const score = (gain / a.cost_inr) * (objective === 'protected_exposure' ? 1 / (1 + a.lead_time_h / 4) : 1);
      if (gain > 0 && (!best || score > best.score)) best = { a, score };
    }
    if (!best) break;
    chosen.push(best.a);
    cost += best.a.cost_inr;
  }
  if (!chosen.length) throw new MockHttpError(422, 'infeasible', 'No action fits this budget and lead time.');
  const pf: Portfolio = {
    id: `pf_mock_${incidentId}_${budget}_${maxLead}_${objective}${overrides.length ? '_edited' : ''}`,
    incident_id: incidentId,
    budget_inr: budget,
    objective,
    actions: chosen.map((a) => a.id),
    total_cost_inr: cost,
    scenario: (() => {
      const sc = scenarioFor(s, incidentId, chosen);
      if (overrides.length) sc.assumptions = [...sc.assumptions, `Edited for this run: ${overrides.map((o) => o.id).join(', ')}.`];
      return sc;
    })(),
    method: 'greedy',
  };
  // Like B: the portfolio is stored on the investigation so it can be approved or assigned.
  inv.portfolios = [...(inv.portfolios ?? []).filter((p) => p.id !== pf.id), pf];
  return pf;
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
