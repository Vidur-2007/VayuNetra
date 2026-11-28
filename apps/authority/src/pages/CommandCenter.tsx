// Agent Command Center (C3 builds the agent graph, hypotheses and mini-map). P0: incident header + the live
// step feed from the investigation stream — steps appear only when their event arrives (§12.7).
import { useState } from 'react';
import { useParams } from 'react-router';
import { AnimatePresence, motion } from 'motion/react';
import type { AgentStep } from '@/contract/types';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { EmptyState, ErrorState, LoadingState } from '@/components/StateViews';
import { streams } from '@/lib/api/endpoints';
import { useIncident, useWardName } from '@/lib/api/hooks';
import { useEventStream } from '@/lib/live/useEventStream';
import { stepReveal } from '@/lib/motion';
import { fmt, fmtTime, humanize } from '@/lib/format';
import { POLLUTANT_LABEL } from '@/lib/naqi';

export default function CommandCenter() {
  const { id = '' } = useParams();
  const incident = useIncident(id);
  const wardName = useWardName();
  const invId = incident.data?.investigation_id;
  const [steps, setSteps] = useState<AgentStep[]>([]);

  useEventStream(invId ? streams.investigation(invId) : null, {
    message: (d) => {
      const s = d as AgentStep;
      setSteps((prev) => (prev.some((p) => p.seq === s.seq) ? prev : [...prev, s].sort((a, b) => a.seq - b.seq)));
    },
  });

  if (incident.isPending) return <LoadingState className="p-6" />;
  if (incident.isError) return <ErrorState className="p-6" error={incident.error} onRetry={() => void incident.refetch()} title="Could not load this incident" />;
  const inc = incident.data;
  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader
        title={`${POLLUTANT_LABEL[inc.pollutant]} ${inc.kind} · ${wardName(inc.ward_id)}`}
        description={inc.summary ?? 'Agents are investigating this event.'}
        actions={
          <span className="text-text-2 text-[13px]">
            {inc.is_replay && '⟲ Replay · '}
            {humanize(inc.status)} · peak <span className="tabular">{fmt(inc.peak_value)}</span> µg/m³
          </span>
        }
      />
      <section aria-label="Agent activity" className="bg-surface rounded-[10px] p-4">
        <h2 className="text-[20px] leading-7 font-semibold">Agent activity</h2>
        {steps.length === 0 ? (
          <EmptyState title="Waiting for the first agent step" body="Steps appear here as the investigation sends them." />
        ) : (
          <ol className="mt-3 grid gap-1" data-testid="step-feed" aria-live="polite">
            <AnimatePresence initial={false}>
              {steps.map((s) => (
                <motion.li key={s.seq} variants={stepReveal} initial="initial" animate="animate" className="grid grid-cols-[4.5rem_1fr] items-baseline gap-x-3 py-1 text-[13px] leading-5 md:grid-cols-[4.5rem_minmax(6rem,10rem)_1fr]">
                  <span className="tabular text-text-2">{fmtTime(s.at, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
                  <span className="truncate">{humanize(s.agent)}</span>
                  <span className="text-text-2 col-start-2 min-w-0 md:col-start-auto md:truncate">
                    {humanize(s.kind)}
                    {s.tool && <span className="text-text"> · {s.tool}</span>}
                    {s.ms !== undefined && <span className="tabular"> · {s.ms} ms</span>}
                  </span>
                </motion.li>
              ))}
            </AnimatePresence>
          </ol>
        )}
      </section>
    </PageTransition>
  );
}
