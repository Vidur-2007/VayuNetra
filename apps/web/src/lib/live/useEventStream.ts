// Live events (D0.3). A's /api/stream (pollution_event, naqi_updated, replay_tick) and B's /api/intel/stream
// (incident_opened, incident_updated, alert_created) are SIGNALS ONLY: we invalidate the matching TanStack
// Query keys and refetch through the API, never render the SSE payload directly. 20 s polling in mock mode.
import { useEffect, useRef, useSyncExternalStore } from 'react';
import { useQueryClient, type QueryClient } from '@tanstack/react-query';
import { API_MODE, DATA_BASE, INTEL_BASE } from '@/lib/api/client';
import { qk } from '@/lib/api/endpoints';

export const MOCK_POLL_MS = 20_000;

export interface StreamEvent {
  kind: string;
  [key: string]: unknown;
}

type Listener = (e: StreamEvent) => void;
const listeners = new Set<Listener>();
type Connection = 'connecting' | 'live' | 'polling' | 'offline';
let connection: Connection = 'connecting';
const connListeners = new Set<() => void>();
const setConnection = (c: Connection) => {
  connection = c;
  connListeners.forEach((l) => l());
};

export function onStreamEvent(cb: Listener): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

export function useLiveConnection(): Connection {
  return useSyncExternalStore(
    (cb) => {
      connListeners.add(cb);
      return () => connListeners.delete(cb);
    },
    () => connection,
    () => connection,
  );
}

function invalidateFor(qc: QueryClient, e: StreamEvent) {
  switch (e.kind) {
    case 'pollution_event':
    case 'naqi_updated':
    case 'replay_tick':
      qc.invalidateQueries({ queryKey: qk.airWards });
      qc.invalidateQueries({ queryKey: qk.hotspots });
      break;
    case 'incident_opened':
    case 'incident_updated':
      qc.invalidateQueries({ queryKey: qk.hotspots });
      break;
    case 'alert_created':
      qc.invalidateQueries({ queryKey: ['vn', 'alerts'] });
      break;
  }
}

/** Mount once near the app root (providers.tsx). */
export function useEventStream() {
  const qc = useQueryClient();
  const sources = useRef<EventSource[]>([]);

  useEffect(() => {
    const emit = (e: StreamEvent) => {
      invalidateFor(qc, e);
      listeners.forEach((l) => l(e));
    };

    if (API_MODE !== 'mock' && typeof EventSource !== 'undefined') {
      setConnection('connecting');
      let openCount = 0;
      const endpoints = [`${DATA_BASE}/stream`, `${INTEL_BASE}/intel/stream`];
      const es = endpoints.map((url) => {
        const source = new EventSource(url);
        source.onopen = () => {
          openCount += 1;
          setConnection('live');
        };
        source.onerror = () => {
          openCount = Math.max(0, openCount - 1);
          setConnection(openCount > 0 ? 'live' : 'offline');
        };
        source.onmessage = (ev) => {
          try {
            emit(JSON.parse(ev.data) as StreamEvent);
          } catch {
            /* heartbeat or non-JSON frame */
          }
        };
        return source;
      });
      sources.current = es;
      return () => es.forEach((s) => s.close());
    }

    // Mock mode: nothing actually changes server-side, but keep queries fresh so the UI never looks frozen.
    setConnection('polling');
    const id = window.setInterval(() => {
      qc.invalidateQueries({ queryKey: qk.airWards });
    }, MOCK_POLL_MS);
    return () => window.clearInterval(id);
  }, [qc]);
}
