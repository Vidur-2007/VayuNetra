// SSE subscription — master §8 streams (A `/stream`, B `/intel/stream`, B `/investigations/{id}/stream`).
//   mock   → src/mocks/streams replays recorded events with realistic timing
//   hybrid → EventSource; if it never opens, falls back to the mock stream (and counts it for the badge)
//   live   → EventSource only (auto-reconnects; B resumes from Last-Event-ID)
// Handlers are keyed by event name; unnamed messages (investigation stream) arrive as 'message'.
import { useEffect, useRef } from 'react';
import { create } from 'zustand';
import { API_MODE, useMockFallbacks, type Service } from '@/lib/api/client';

export type StreamStatus = 'connecting' | 'live' | 'mock' | 'offline';
export interface StreamSpec {
  service: Service;
  path: string;
  url: string;
}
export type StreamHandlers = Record<string, (data: unknown, lastEventId?: string) => void>;

interface StatusStore {
  byPath: Record<string, StreamStatus>;
  set: (path: string, s: StreamStatus | null) => void;
}
/** Connection status per stream path (drives the live dot in the top bar). */
export const useStreamStatus = create<StatusStore>((set) => ({
  byPath: {},
  set: (path, s) =>
    set((st) => {
      const next = { ...st.byPath };
      if (s === null) delete next[path];
      else next[path] = s;
      return { byPath: next };
    }),
}));

const parse = (raw: string) => {
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return raw;
  }
};

/** Opens the mock replay for `path`. Returns a close function. */
async function openMock(path: string, emit: (event: string, data: unknown, id?: string) => void, isCancelled: () => boolean) {
  const m = await import('@/mocks/streams');
  if (isCancelled()) return () => undefined;
  return m.openMockStream(path, emit);
}

export function useEventStream(spec: StreamSpec | null, handlers: StreamHandlers) {
  const ref = useRef(handlers);
  ref.current = handlers;
  const key = spec?.url ?? null;

  useEffect(() => {
    if (!spec) return;
    const setStatus = useStreamStatus.getState().set;
    let cancelled = false;
    let close: () => void = () => undefined;
    const emit = (event: string, data: unknown, id?: string) => {
      if (!cancelled) ref.current[event]?.(data, id);
    };

    const startMock = () => {
      setStatus(spec.path, 'mock');
      void openMock(spec.path, emit, () => cancelled).then((c) => {
        if (cancelled) c();
        else close = c;
      });
    };

    if (API_MODE === 'mock') {
      startMock();
    } else {
      setStatus(spec.path, 'connecting');
      const es = new EventSource(spec.url);
      let opened = false;
      const names = Object.keys(ref.current).filter((n) => n !== 'message');
      const listeners = names.map((n) => {
        const fn = (e: MessageEvent) => emit(n, parse(e.data), e.lastEventId);
        es.addEventListener(n, fn as EventListener);
        return [n, fn] as const;
      });
      es.onmessage = (e) => emit('message', parse(e.data), e.lastEventId);
      es.onopen = () => {
        opened = true;
        setStatus(spec.path, 'live');
      };
      es.onerror = () => {
        if (!opened && API_MODE === 'hybrid') {
          es.close();
          useMockFallbacks.getState().record(`${spec.service}:${spec.path}`);
          startMock();
          return;
        }
        setStatus(spec.path, es.readyState === EventSource.CLOSED ? 'offline' : 'connecting');
      };
      close = () => {
        listeners.forEach(([n, fn]) => es.removeEventListener(n, fn as EventListener));
        es.close();
      };
    }

    return () => {
      cancelled = true;
      close();
      setStatus(spec.path, null);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-subscribe only when the URL changes
  }, [key]);
}
