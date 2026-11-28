// Mock SSE streams for VITE_API_MODE=mock (and hybrid fallback). Same event names and payloads as A and B:
//   /stream                      → replay_tick (ReplayState), pollution_event (PollutionEvent)
//   /intel/stream                → incident_opened / incident_updated (Incident), alert_created (Alert)
//   /investigations/{id}/stream  → unnamed AgentStep messages (already-emitted steps first, then live)
import { db, openDemoIncident, publish, subscribe } from './db';
import { mockFlags } from './flags';

type Emit = (event: string, data: unknown, id?: string) => void;

/** Seconds after the first data-stream subscriber before the demo spike fires (demo beat 0:00–0:30). */
export const DEMO_EVENT_DELAY_MS = 7000;
const TICK_MS = 6000;

let ticker: ReturnType<typeof setInterval> | null = null;
let eventTimer: ReturnType<typeof setTimeout> | null = null;

function startDataFeed() {
  if (!ticker)
    ticker = setInterval(async () => {
      const s = await db();
      if (!s.replay.active) return;
      const t = Date.parse(s.replay.clock ?? '2025-10-20T15:30:00Z') + (s.replay.step_h ?? 1) * 3_600_000;
      s.replay = { ...s.replay, clock: new Date(t).toISOString().replace('.000', '') };
      publish('data', 'replay_tick', s.replay);
    }, TICK_MS);
  if (!eventTimer)
    eventTimer = setTimeout(async () => {
      const s = await db();
      if (s.demoOpened) return;
      publish('data', 'pollution_event', s.event);
      setTimeout(() => void openDemoIncident(), 900);
    }, DEMO_EVENT_DELAY_MS / mockFlags.speed());
}

export function openMockStream(path: string, emit: Emit): () => void {
  if (path === '/stream') {
    startDataFeed();
    void db().then((s) => emit('replay_tick', s.replay));
    return subscribe('data', emit);
  }
  if (path === '/intel/stream') return subscribe('intel', emit);

  const m = /^\/investigations\/([^/]+)\/stream$/.exec(path);
  if (m) {
    const id = decodeURIComponent(m[1]);
    let closed = false;
    let unsub: () => void = () => undefined;
    void (async () => {
      const s = await db();
      if (id === 'inv_diwali_kkp' && !s.demoOpened) await openDemoIncident();
      if (closed) return;
      // Replay what has already happened (as B does with ?after=0), then follow live.
      for (const step of s.runs.get(id)?.emitted ?? []) emit('message', step, String(step.seq));
      unsub = subscribe(`investigation:${id}`, emit);
    })();
    return () => {
      closed = true;
      unsub();
    };
  }
  console.warn('[mock-stream] unknown stream', path);
  return () => undefined;
}
