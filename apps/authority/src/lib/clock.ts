// Age reference. During a replay, timestamps that belong to the replay window (within 7 days of the replay
// clock) are aged against the replay clock — its own "now" — and everything else against wall time.
import type { Origin } from '@/contract/types';
import { useReplayState } from '@/lib/api/hooks';

const WINDOW_MS = 7 * 24 * 3_600_000;

/** The replay clock when a replay is running, else undefined (callers fall back to Date.now()). */
export function useReplayNow(): number | undefined {
  const { data } = useReplayState();
  return data?.active && data.clock ? Date.parse(data.clock) : undefined;
}

/** "Now" for ageing `iso`: the replay clock if `iso` is replay-era data (or origin is replay), else undefined. */
export function useAgeNow(iso?: string, origin?: Origin): number | undefined {
  const replay = useReplayNow();
  if (replay === undefined) return undefined;
  if (origin === 'replay') return replay;
  const t = iso ? Date.parse(iso) : NaN;
  return !Number.isNaN(t) && Math.abs(t - replay) < WINDOW_MS ? replay : undefined;
}

/** Back-compat: origin-only variant. */
export const useNowFor = (origin?: Origin) => useAgeNow(undefined, origin);

/** Non-hook form of the window rule: the replay clock if `iso` lies within 7 days of it, else undefined. */
export function replayRef(iso: string | undefined, replayNow: number | undefined): number | undefined {
  if (replayNow === undefined || !iso) return undefined;
  const t = Date.parse(iso);
  return !Number.isNaN(t) && Math.abs(t - replayNow) < WINDOW_MS ? replayNow : undefined;
}
