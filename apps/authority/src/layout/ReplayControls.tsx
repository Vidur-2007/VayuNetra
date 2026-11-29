// Replay controls (C11): pick an episode, start/stop, step one hour, or play (one step every 4 s, with pause).
// Lives on the top-bar replay indicator so it works from every screen.
import { useEffect, useState } from 'react';
import { Popover } from 'radix-ui';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Pause, Play, SkipForward, Square } from 'lucide-react';
import type { ReplayState } from '@/contract/types';
import { Button } from '@/components/ui/button';
import { errorMessage } from '@/lib/api/client';
import { api, qk } from '@/lib/api/endpoints';
import { useReplayState } from '@/lib/api/hooks';
import { fmtDateTime, humanize } from '@/lib/format';
import { useTranslation } from 'react-i18next';

/** A's replay episodes (data/replay/episodes.json). A has no list endpoint; ids are stable. */
export const EPISODES = [
  { id: 'diwali_2025', name: 'Diwali 2025 night spike' },
  { id: 'bhogi_2025', name: 'Bhogi morning bonfires' },
  { id: 'construction_synthetic', name: 'Construction-dust spike (synthetic)' },
];
const PLAY_MS = 4000;

export function ReplayControls() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { data } = useReplayState();
  const [episode, setEpisode] = useState(data?.episode_id ?? EPISODES[0].id);
  const [playing, setPlaying] = useState(false);
  const set = (r: ReplayState) => qc.setQueryData(qk.replay, r);
  const start = useMutation({ mutationFn: () => api.replayStart(episode), onSuccess: set });
  const step = useMutation({ mutationFn: () => api.replayStep(1), onSuccess: set, onError: () => setPlaying(false) });
  const stop = useMutation({ mutationFn: () => api.replayStop(), onSuccess: (r) => (set(r), setPlaying(false)) });
  const active = !!data?.active;

  useEffect(() => {
    if (data?.episode_id) setEpisode(data.episode_id);
  }, [data?.episode_id]);

  useEffect(() => {
    if (!playing || !active) return;
    const id = setInterval(() => step.mutate(), PLAY_MS);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, active]);

  const err = start.error ?? step.error ?? stop.error;

  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button
          type="button"
          data-testid="replay-indicator"
          className="bg-surface-2 text-text hover:bg-line inline-flex h-11 items-center gap-1.5 rounded-[10px] px-2.5 text-[13px] whitespace-nowrap md:h-8"
          aria-label={active ? `${t('shell.replay')} ${humanize(data?.episode_id ?? '')}, open replay controls` : 'Open replay controls'}
        >
          <span aria-hidden>⟲</span>
          <span>{active ? t('shell.replay') : t('shell.replay_off')}</span>
          {active && <span className="text-text-2 hidden md:inline">· {humanize(data?.episode_id ?? '')}</span>}
          {active && data?.clock && <span className="tabular text-text-2 hidden lg:inline">· {fmtDateTime(data.clock)} IST</span>}
          {playing && <span className="text-text-2">▶</span>}
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} className="bg-surface-2 text-text z-50 grid w-72 gap-3 rounded-[18px] p-4 outline-none" data-testid="replay-controls">
          <p className="text-[14px] font-medium">Replay</p>
          <label className="grid gap-1 text-[13px]">
            <span className="text-text-2">Episode</span>
            <select value={episode} onChange={(e) => setEpisode(e.target.value)} className="bg-bg border-line h-10 rounded-[10px] border px-2 md:h-8" data-testid="replay-episode">
              {EPISODES.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}
                </option>
              ))}
            </select>
          </label>
          <p className="text-text-2 text-[13px]" data-testid="replay-clock">
            {active ? `Clock ${fmtDateTime(data?.clock)} IST · ${humanize(data?.episode_id ?? '')}` : 'Replay is off: screens show the latest data.'}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => start.mutate()} disabled={start.isPending} data-testid="replay-start">
              {active && data?.episode_id === episode ? 'Restart' : 'Start'}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => step.mutate()} disabled={!active || step.isPending} data-testid="replay-step" aria-label="Step one hour">
              <SkipForward aria-hidden /> 1 h
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setPlaying((p) => !p)} disabled={!active} aria-pressed={playing} data-testid="replay-play">
              {playing ? <Pause aria-hidden /> : <Play aria-hidden />}
              {playing ? 'Pause' : 'Play'}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => stop.mutate()} disabled={!active || stop.isPending} data-testid="replay-stop">
              <Square aria-hidden /> Stop
            </Button>
          </div>
          {err && (
            <p role="alert" className="text-[13px]">
              {errorMessage(err)}
            </p>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
