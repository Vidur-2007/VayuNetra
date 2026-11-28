// Age reference: replay data is aged against the replay clock (its own "now"), everything else against wall time.
import type { Origin } from '@/contract/types';
import { useReplayState } from '@/lib/api/hooks';

export function useNowFor(origin?: Origin): number | undefined {
  const { data } = useReplayState();
  if (origin === 'replay' && data?.active && data.clock) return Date.parse(data.clock);
  return undefined;
}

/** The replay clock when a replay is running, else undefined (callers fall back to Date.now()). */
export function useReplayNow(): number | undefined {
  const { data } = useReplayState();
  return data?.active && data.clock ? Date.parse(data.clock) : undefined;
}
