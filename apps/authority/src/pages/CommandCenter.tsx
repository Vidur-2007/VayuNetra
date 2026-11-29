// Agent Command Center (C3): agent graph left, live feed right, hypotheses bottom (§12.8).
// Everything that moves is driven by the investigation SSE stream: the graph is `reduceSteps(received)`, the
// hypotheses are fetched only after `hypothesis_ranked` arrives. Primary action: "Approve findings".
// Bright moment: the leading-hypothesis card resolving.
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react';
import type { AgentStep, Evidence } from '@/contract/types';
import { AgentGraph } from '@/components/command/AgentGraph';
import { Hypotheses } from '@/components/command/Hypotheses';
import { ReportPanel } from '@/components/command/ReportPanel';
import { rejectedSources, StepFeed } from '@/components/command/StepFeed';
import { OriginBadge } from '@/components/OriginBadge';
import { PageTransition } from '@/components/PageTransition';
import { EmptyState, ErrorState, LoadingState, StaleBanner } from '@/components/StateViews';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { AGENTS, reduceSteps } from '@/lib/agentGraph';
import { api, qk, streams } from '@/lib/api/endpoints';
import { useIncident, useInvestigation, useWardName } from '@/lib/api/hooks';
import { replayRef, useReplayNow } from '@/lib/clock';
import { ageLabel, fmt, fmtTime, humanize } from '@/lib/format';
import { useEventStream, useStreamStatus } from '@/lib/live/useEventStream';
import { POLLUTANT_LABEL } from '@/lib/naqi';

const EvidenceMap = lazy(() => import('@/components/command/EvidenceMap'));
const LABEL = new Map(AGENTS.map((a) => [a.id, a.label]));
/** Steps after which the investigation document has new content worth refetching. */
const REFETCH_ON = new Set(['hypothesis_ranked', 'awaiting_approval', 'report_ready', 'run_finished', 'run_failed', 'verifier_decision']);

export default function CommandCenter() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const qc = useQueryClient();
  const incident = useIncident(id);
  const invId = incident.data?.investigation_id;
  const [steps, setSteps] = useState<AgentStep[]>([]);
  const [filter, setFilter] = useState<string | null>(null);
  const [focused, setFocused] = useState<string | null>(null);
  const wardName = useWardName();
  const replayNow = useReplayNow();

  // Reset when switching incidents.
  useEffect(() => {
    setSteps([]);
    setFilter(null);
    setFocused(null);
  }, [invId]);

  const spec = useMemo(() => (invId ? streams.investigation(invId) : null), [invId]);
  useEventStream(spec, {
    message: (d) => {
      const s = d as AgentStep;
      setSteps((prev) => (prev.some((p) => p.seq === s.seq) ? prev : [...prev, s].sort((a, b) => a.seq - b.seq)));
      const evidenceArrived = !!(s.output as { evidence?: unknown } | undefined)?.evidence;
      if (REFETCH_ON.has(s.kind) || evidenceArrived || s.tool === 'episode_risk' || s.tool === 'optimise') {
        if (invId) void qc.invalidateQueries({ queryKey: qk.investigation(invId) });
        void qc.invalidateQueries({ queryKey: qk.incident(id) });
      }
    },
  });
  const streamStatus = useStreamStatus((st) => (spec ? st.byPath[spec.path] : undefined));

  const graph = useMemo(() => reduceSteps(steps), [steps]);
  const ranked = steps.some((s) => s.kind === 'hypothesis_ranked');
  // Fetch the investigation only once something it holds has been announced by the stream.
  const investigation = useInvestigation(steps.length ? invId : undefined);
  const inv = investigation.data;
  const evidence = useMemo(() => new Map<string, Evidence>((inv?.evidence ?? []).map((e) => [e.id, e])), [inv?.evidence]);

  const start = useMutation({
    mutationFn: () => api.investigate(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.incident(id) }),
  });

  const focus = useCallback((evId: string) => setFocused((f) => (f === evId ? null : evId)), []);

  if (incident.isPending)
    return (
      <div className="grid gap-4 p-4 md:p-6" data-testid="state-loading">
        <Skeleton className="h-16 w-2/3" />
        <div className="grid gap-4 lg:grid-cols-[minmax(300px,420px)_1fr]">
          <Skeleton className="h-[480px]" />
          <Skeleton className="h-[480px]" />
        </div>
      </div>
    );
  if (incident.isError) return <ErrorState className="p-6" error={incident.error} onRetry={() => void incident.refetch()} title="Could not load this incident" />;

  const inc = incident.data;
  const awaiting = inc.status === 'awaiting_approval';
  const approved = ['action_assigned', 'verifying', 'closed'].includes(inc.status);
  const running = AGENTS.filter((a) => graph.nodes[a.id].state === 'running').map((a) => a.label);
  const rejected = steps.filter((s) => s.kind === 'verifier_decision').flatMap((s) => rejectedSources((s.output ?? {}) as Record<string, unknown>));
  const dismissedReason = steps.map((s) => (s.output as { reason?: string } | undefined)?.reason).find(Boolean);

  return (
    <PageTransition className="p-4 md:p-6">
      <header className="flex flex-wrap items-start justify-between gap-4 pb-4">
        <div className="min-w-0">
          <p className="text-text-2 text-[13px]">
            <Link to="/incident" className="hover:text-text">
              {t('nav.command')}
            </Link>{' '}
            · {humanize(inc.status)}
          </p>
          <h1 className="font-display mt-1 text-[28px] leading-[34px] font-semibold">
            {POLLUTANT_LABEL[inc.pollutant]} {inc.kind} · {wardName(inc.ward_id)}
          </h1>
          <p className="text-text-2 mt-1 flex flex-wrap items-center gap-x-2 text-[14px]">
            <span>
              Peak <span className="tabular text-text">{fmt(inc.peak_value)}</span> µg/m³
            </span>
            <span aria-hidden>·</span>
            <OriginBadge origin={inc.is_replay ? 'replay' : 'observed'} />
            <span aria-hidden>·</span>
            <span>detected {ageLabel(inc.detected_at, replayRef(inc.detected_at, replayNow))}</span>
            <span aria-hidden>·</span>
            <span>{humanize(inc.severity)}</span>
          </p>
          {/* B's summary names the leading hypothesis, so it waits for the ranking event like everything else. */}
          {inc.summary && ranked && <p className="mt-2 max-w-prose text-[15px]">{inc.summary}</p>}
        </div>
        <div className="flex flex-col items-start gap-1 md:items-end">
          {approved ? (
            <Button asChild variant="outline">
              <Link to="/incidents">Open in Incident Command</Link>
            </Button>
          ) : (
            <Button asChild={awaiting} variant="primary" disabled={!awaiting} data-testid="approve-findings">
              {awaiting ? <Link to={`/mitigation/${inc.id}`}>{t('action.approve_findings')}</Link> : <span>{t('action.approve_findings')}</span>}
            </Button>
          )}
          <p className="text-text-2 text-[12px]">
            {awaiting ? 'Choose a portfolio, then approve.' : approved ? 'Approved. Actions are assigned.' : inc.status === 'dismissed' ? 'Dismissed.' : 'Available when the agents finish.'}
          </p>
        </div>
      </header>

      {streamStatus === 'offline' && <StaleBanner className="mb-4">Live updates paused. Showing the {steps.length} steps received so far.</StaleBanner>}
      {inc.status === 'dismissed' && (
        <div className="bg-surface-2 mb-4 rounded-[10px] px-3 py-2 text-[14px]" role="status">
          Dismissed{dismissedReason ? `: ${dismissedReason}` : ''}.
        </div>
      )}

      {!invId ? (
        <EmptyState
          title="No investigation for this incident"
          body="Investigations start on their own for detected events. You can start one by hand."
          action={
            <Button variant="primary" onClick={() => start.mutate()} disabled={start.isPending}>
              Start investigation
            </Button>
          }
        />
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[minmax(300px,420px)_1fr]">
            <section aria-labelledby="graph-title" className="bg-surface rounded-[18px] p-4">
              <div className="flex items-baseline justify-between gap-3">
                <h2 id="graph-title" className="text-[20px] leading-7 font-semibold">
                  Agents
                </h2>
                <span className="text-text-2 text-[12px]" data-testid="run-status">
                  {graph.finished ? 'Run finished' : graph.failed ? 'Run failed' : running.length ? `${running.join(', ')} running` : graph.nodes.human_approval.state === 'waiting' ? 'Waiting for your approval' : steps.length ? 'Between steps' : 'Not started'}
                </span>
              </div>
              <div className="mt-3 flex justify-center">
                <AgentGraph graph={graph} selected={filter} onSelect={setFilter} />
              </div>
              <p className="text-text-2 mt-2 text-[12px]">○ not started · ◐ running · ✓ done · ◇ waiting for you · ✗ failed. Select an agent to filter the feed.</p>
            </section>

            <section aria-labelledby="feed-title" className="bg-surface min-w-0 rounded-[18px] p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 id="feed-title" className="text-[20px] leading-7 font-semibold">
                  Live feed
                </h2>
                <span className="tabular text-text-2 text-[12px]">
                  {steps.length} steps{steps.length ? ` · last ${fmtTime(steps.at(-1)!.at, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}` : ''}
                </span>
              </div>
              {filter && (
                <button type="button" onClick={() => setFilter(null)} className="bg-surface-2 hover:bg-line mt-2 inline-flex min-h-11 items-center gap-1.5 rounded-[10px] px-2 text-[13px] md:min-h-8">
                  {LABEL.get(filter)} only <X className="size-3.5" aria-label="Show all agents" />
                </button>
              )}
              {steps.length === 0 ? (
                <EmptyState title="Waiting for the first agent step" body="Steps appear here the moment the investigation sends them." />
              ) : (
                <div className="mt-2">
                  <StepFeed steps={steps} filter={filter} evidence={evidence} onEvidence={focus} />
                </div>
              )}
            </section>
          </div>

          <section aria-labelledby="hyp-title" className="bg-surface mt-4 rounded-[18px] p-4" data-testid="hypotheses-section">
            <h2 id="hyp-title" className="text-[20px] leading-7 font-semibold">
              Probable sources
            </h2>
            {!ranked ? (
              <p className="text-text-2 mt-2 text-[14px]">Hypotheses appear when source attribution finishes ranking the evidence.</p>
            ) : investigation.isPending ? (
              <LoadingState className="mt-3" rows={2} />
            ) : investigation.isError ? (
              <ErrorState error={investigation.error} onRetry={() => void investigation.refetch()} title="Could not load the hypotheses" />
            ) : !inv?.hypotheses.length ? (
              <EmptyState title="No hypothesis passed the evidence check" body="The agents found too little evidence to rank sources for this event." />
            ) : (
              <div className="mt-3 grid gap-4 xl:grid-cols-[1fr_380px]">
                {rejected.length > 0 && (
                  <p className="text-text-2 text-[13px] xl:col-span-2" data-testid="rejected-hypotheses">
                    Not shown, not enough independent evidence: {rejected.join(', ')}.
                  </p>
                )}
                <Hypotheses hypotheses={inv.hypotheses} evidence={evidence} focused={focused} onFocus={focus} />
                <div className="grid content-start gap-2">
                  <h3 className="text-[14px] font-medium">Where the evidence is</h3>
                  <div className="h-[300px]">
                    <Suspense fallback={<Skeleton className="h-full" />}>
                      <EvidenceMap center={{ lat: inc.lat, lng: inc.lng }} evidence={inv.evidence} focused={focused} onFocus={focus} />
                    </Suspense>
                  </div>
                  {focused && evidence.get(focused) && (
                    <p className="text-[13px]" data-testid="focused-evidence">
                      <span className="tabular text-text-2 mr-1">{focused}</span>
                      {evidence.get(focused)!.summary}
                      {evidence.get(focused)!.lat === undefined && <span className="text-text-2"> (no location)</span>}
                    </p>
                  )}
                </div>
              </div>
            )}
          </section>
          {/* The report appears only once the reporter's report_ready step has arrived. */}
          {/* The report appears once the reporter's report_ready step arrives, or B's approval returns the finished run. */}
          {inv?.report && (steps.some((st) => st.kind === 'report_ready') || inv.status === 'finished') && <ReportPanel report={inv.report} />}
        </>
      )}
    </PageTransition>
  );
}
