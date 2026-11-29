// In-memory mock backend state: fixtures (from Part A and Part B, see scripts/sync-fixtures.mjs), the event bus
// behind the mock SSE streams, and the investigation replay engine. Resets on page reload (cold-start demo).
import { mockFlags } from './flags';
import type {
  AgentStep,
  Alert,
  Assignment,
  CitizenReport,
  Incident,
  Investigation,
  PollutionEvent,
  ReplayState,
  Report,
  Verification,
} from '@/contract/types';

// ---------------------------------------------------------------- fixtures (lazy per file)

const loaders = import.meta.glob<unknown>('./fixtures/*.json', { import: 'default' });
const jsonl = import.meta.glob<string>('./streams/*.jsonl', { query: '?raw', import: 'default' });

export async function fixture<T>(name: string): Promise<T> {
  const load = loaders[`./fixtures/${name}.json`];
  if (!load) throw new Error(`mock fixture missing: ${name}`);
  // structuredClone: mutations to mock state must never leak into the cached module.
  return structuredClone((await load()) as T);
}

interface Recorded {
  delay_ms: number;
  step: AgentStep;
}
async function recording(name: string): Promise<Recorded[]> {
  const load = jsonl[`./streams/${name}.jsonl`];
  if (!load) return [];
  return (await load())
    .split('\n')
    .filter(Boolean)
    .map((l) => JSON.parse(l) as Recorded);
}

// ---------------------------------------------------------------- event bus (mock SSE)

export type Channel = 'data' | 'intel' | `investigation:${string}`;
type Listener = (event: string, data: unknown, id?: string) => void;
const listeners = new Map<Channel, Set<Listener>>();

export function subscribe(ch: Channel, fn: Listener) {
  if (!listeners.has(ch)) listeners.set(ch, new Set());
  listeners.get(ch)!.add(fn);
  return () => listeners.get(ch)?.delete(fn);
}
export function publish(ch: Channel, event: string, data: unknown, id?: string) {
  listeners.get(ch)?.forEach((fn) => fn(event, data, id));
}

// ---------------------------------------------------------------- state

/** The demo incident opened by the mock pollution event (B stub id). */
export const DEMO_INCIDENT_ID = 'inc_diwali_kkp';

interface State {
  incidents: Incident[];
  /** Full recorded investigations (what the run will reveal). */
  full: Map<string, Investigation>;
  runs: Map<string, Run>;
  alerts: Alert[];
  assignments: Assignment[];
  reports: CitizenReport[];
  verifications: Verification[];
  reportTemplate: Report;
  replay: ReplayState;
  event: PollutionEvent;
  demoOpened: boolean;
}

let statePromise: Promise<State> | null = null;

export function db(): Promise<State> {
  return (statePromise ??= (async () => {
    const [incidents, investigations, alerts, assignments, reports, reportTemplate, event, verifications] = await Promise.all([
      fixture<Incident[]>('b_incidents'),
      fixture<Investigation[]>('b_investigations'),
      fixture<Alert[]>('b_alerts'),
      fixture<Assignment[]>('b_assignments'),
      fixture<CitizenReport[]>('b_citizen_reports'),
      fixture<Report>('b_report_template'),
      fixture<PollutionEvent>('b_pollution_event'),
      fixture<Verification[]>('b_verifications'),
    ]);
    const full = new Map<string, Investigation>();
    for (const inv of investigations) full.set(inv.id, inv);
    const state: State = {
      // The Diwali incident is not open at cold start: the mock pollution event opens it (demo beat 0:00).
      incidents: incidents.filter((i) => i.id !== DEMO_INCIDENT_ID),
      full,
      runs: new Map(),
      alerts: alerts.filter((a) => a.incident_id !== DEMO_INCIDENT_ID),
      assignments,
      reports,
      verifications,
      reportTemplate,
      replay: { active: true, episode_id: 'diwali_2025', clock: '2025-10-20T16:30:00Z', step_h: 1 },
      event,
      demoOpened: false,
    };
    const diwali = incidents.find((i) => i.id === DEMO_INCIDENT_ID);
    if (diwali) pendingDemo = diwali;
    for (const inv of investigations) {
      const run = new Run(inv.id, await recording(inv.id));
      state.runs.set(inv.id, run);
      // Finished runs (Bhogi, sensor fault) are complete from the start.
      if (inv.status === 'finished') run.completeNow(state);
    }
    return state;
  })());
}

let pendingDemo: Incident | null = null;

/** Opens the demo incident (called by the mock pollution event, or on first direct access). */
export async function openDemoIncident(): Promise<Incident | null> {
  const s = await db();
  if (s.demoOpened || !pendingDemo) return s.incidents.find((i) => i.id === DEMO_INCIDENT_ID) ?? null;
  s.demoOpened = true;
  const inc: Incident = { ...pendingDemo, status: 'detected' };
  s.incidents.unshift(inc);
  publish('intel', 'incident_opened', inc);
  // The investigation starts on its own (§2 principle 5: event-driven, nobody clicks).
  setTimeout(() => s.runs.get(inc.investigation_id!)?.start(s), 1200);
  return inc;
}

export function setIncident(s: State, id: string, patch: Partial<Incident>) {
  const i = s.incidents.findIndex((x) => x.id === id);
  if (i < 0) return null;
  s.incidents[i] = { ...s.incidents[i], ...patch };
  publish('intel', 'incident_updated', s.incidents[i]);
  return s.incidents[i];
}

// ---------------------------------------------------------------- investigation replay engine

/** Replays a recorded run step by step; the investigation view only reveals what has been emitted. */
export class Run {
  emitted: AgentStep[] = [];
  private queue: Recorded[];
  private timer: ReturnType<typeof setTimeout> | null = null;
  started = false;
  status: Investigation['status'] = 'running';
  revealed = { evidence: 0, hypotheses: false, forecast: false, portfolios: false, report: false };
  report?: Report;
  approvedPortfolio?: string;

  constructor(
    readonly id: string,
    recorded: Recorded[],
  ) {
    this.queue = [...recorded];
  }

  start(s: State) {
    if (this.started) return;
    this.started = true;
    const inv = s.full.get(this.id);
    if (inv) setIncident(s, inv.incident_id, { status: 'investigating' });
    this.next(s);
  }

  /** Append more recorded steps (reporter after approval) and continue. */
  extend(s: State, more: Recorded[]) {
    const base = this.emitted.length ? this.emitted[this.emitted.length - 1].seq : 0;
    this.queue.push(...more.map((r, i) => ({ ...r, step: { ...r.step, seq: base + i + 1 } })));
    this.status = 'running';
    if (!this.timer) this.next(s);
  }

  completeNow(s: State) {
    this.started = true;
    while (this.queue.length) this.apply(s, this.queue.shift()!.step, false);
    this.revealed = { evidence: Infinity, hypotheses: true, forecast: true, portfolios: true, report: true };
    const inv = s.full.get(this.id);
    this.status = inv?.status ?? 'finished';
    this.report = inv?.report;
  }

  private next(s: State) {
    const rec = this.queue.shift();
    if (!rec) {
      this.timer = null;
      return;
    }
    this.timer = setTimeout(() => {
      this.apply(s, { ...rec.step, at: new Date().toISOString() }, true);
      this.next(s);
    }, rec.delay_ms / mockFlags.speed());
  }

  private apply(s: State, step: AgentStep, live: boolean) {
    this.emitted.push(step);
    const inv = s.full.get(this.id);
    // Each finding / analysis result after data collection surfaces one more evidence item.
    if ((step.kind === 'finding' || step.kind === 'tool_result') && step.agent !== 'data_agent') this.revealed.evidence += 1;
    if (step.tool === 'forecast' || step.tool === 'episode_risk') this.revealed.forecast = true;
    if (step.kind === 'hypothesis_ranked') this.revealed.hypotheses = true;
    if (step.agent === 'mitigation_agent' && step.kind === 'tool_result') this.revealed.portfolios = true;
    if (step.kind === 'awaiting_approval') {
      this.status = 'awaiting_approval';
      if (inv && live) setIncident(s, inv.incident_id, { status: 'awaiting_approval' });
    }
    if (step.kind === 'report_ready') this.revealed.report = true;
    if (step.kind === 'run_finished') {
      this.status = 'finished';
      if (inv && live) {
        setIncident(s, inv.incident_id, { status: 'action_assigned' });
        const alert: Alert = {
          id: `al_${inv.incident_id}_approved`,
          audience: 'citizen',
          ward_id: s.incidents.find((i) => i.id === inv.incident_id)?.ward_id ?? '',
          kind: 'incident',
          severity: 'severe',
          message: this.report?.alerts ?? { en: '', hi: '', te: '' },
          created_at: new Date().toISOString(),
          incident_id: inv.incident_id,
        };
        s.alerts.unshift(alert);
        publish('intel', 'alert_created', alert);
      }
    }
    if (step.kind === 'run_failed') this.status = 'failed';
    if (live) publish(`investigation:${this.id}`, 'message', step, String(step.seq));
  }

  /** The investigation as the API would return it right now. */
  view(s: State): Investigation | null {
    const inv = s.full.get(this.id);
    if (!inv) return null;
    return {
      id: inv.id,
      incident_id: inv.incident_id,
      status: this.status,
      steps: [...this.emitted],
      evidence: this.revealed.hypotheses ? inv.evidence : inv.evidence.slice(0, this.revealed.evidence),
      hypotheses: this.revealed.hypotheses ? inv.hypotheses : [],
      ...(this.revealed.forecast && inv.forecast ? { forecast: inv.forecast } : {}),
      ...(this.revealed.forecast && inv.episode ? { episode: inv.episode } : {}),
      ...(this.revealed.portfolios && inv.portfolios ? { portfolios: inv.portfolios } : {}),
      ...(this.revealed.report && (this.report ?? inv.report) ? { report: this.report ?? inv.report } : {}),
    };
  }
}

export { recording };
