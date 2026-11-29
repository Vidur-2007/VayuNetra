// Mitigation Studio (C5 + C6): budget on top, editable assumptions and source sliders left, scenario chart and
// the three labelled outputs right. "Run optimiser" builds a portfolio; "Compare" runs a second budget or
// objective side by side. Choosing a portfolio and approving it resumes the investigation (reporter → alerts).
// Primary action: "Approve and assign". Bright moment: the forecast curve dropping when the optimiser runs.
import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import type { Action, Portfolio, SourceCategory } from '@/contract/types';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { RangeBar } from '@/components/RangeBar';
import { EmptyState, ErrorState, QueryView } from '@/components/StateViews';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { ActionTable, applyEdits, type ActionEdit } from '@/components/mitigation/ActionTable';
import { CompareTable, objectiveLabel, Outputs, PortfolioCard } from '@/components/mitigation/Portfolio';
import { ApiRequestError, errorMessage } from '@/lib/api/client';
import { api, qk, type Objective } from '@/lib/api/endpoints';
import { useActions, useIncident, useIncidents, useVerification, useWardName } from '@/lib/api/hooks';
import { useDebounced } from '@/lib/useDebounced';
import { fmt, fmtInr, humanize } from '@/lib/format';
import { POLLUTANT_LABEL } from '@/lib/naqi';
import { SOURCE_LABEL } from '@/lib/sources';
import { cn } from '@/lib/utils';

const ScenarioChart = lazy(() => import('@/components/mitigation/ScenarioChart').then((m) => ({ default: m.ScenarioChart })));

export default function Mitigation() {
  const { incidentId } = useParams();
  return incidentId ? <Studio id={incidentId} /> : <PickIncident />;
}

function PickIncident() {
  const { t } = useTranslation();
  const incidents = useIncidents();
  const wardName = useWardName();
  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader title={t('page.mitigation')} description={t('page.mitigation_desc')} />
      <QueryView
        query={incidents}
        isEmpty={(d) => !d.some((i) => i.investigation_id && i.status !== 'dismissed')}
        empty={<EmptyState title="No incident to plan for" body="Mitigation opens once an investigation has ranked the probable sources of an incident." />}
      >
        {(rows) => (
          <ul className="grid gap-2" data-testid="mitigation-incidents">
            {rows
              .filter((i) => i.investigation_id && i.status !== 'dismissed')
              .map((i) => (
                <li key={i.id}>
                  <Link to={`/mitigation/${i.id}`} className="bg-surface hover:bg-surface-2 flex flex-wrap items-baseline justify-between gap-2 rounded-[18px] px-4 py-3 transition-colors">
                    <span className="font-medium">
                      {POLLUTANT_LABEL[i.pollutant]} {i.kind} · {wardName(i.ward_id)}
                    </span>
                    <span className="text-text-2 text-[13px]">{humanize(i.status)}</span>
                  </Link>
                </li>
              ))}
          </ul>
        )}
      </QueryView>
    </PageTransition>
  );
}

const mid = (a: Action) => (a.effect_low + a.effect_high) / 2;

function Studio({ id }: { id: string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const incident = useIncident(id);
  const actionsQ = useActions();
  const verification = useVerification(id);
  const wardName = useWardName();

  const inv = incident.data?.investigation;
  const hyps = useMemo(() => [...(inv?.hypotheses ?? [])].sort((a, b) => a.rank - b.rank), [inv?.hypotheses]);

  const [edits, setEdits] = useState<Record<string, Partial<ActionEdit>>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [sliders, setSliders] = useState<Partial<Record<SourceCategory, number>>>({});
  const [budget, setBudget] = useState(150000);
  const [lead, setLead] = useState(6);
  const [objective, setObjective] = useState<Objective>('reduction');
  const [budgetB, setBudgetB] = useState(400000);
  const [objectiveB, setObjectiveB] = useState<Objective>('reduction');
  const [pA, setPA] = useState<Portfolio | null>(null);
  const [pB, setPB] = useState<Portfolio | null>(null);
  const [view, setView] = useState<'manual' | 'a' | 'b'>('manual');
  const [chosen, setChosen] = useState<string | null>(null);
  const [note, setNote] = useState('');

  const actions = useMemo(() => (actionsQ.data ?? []).map((a) => applyEdits(a, edits[a.id])), [actionsQ.data, edits]);

  // Manual scenario: source reductions (fractions 0–1) → POST /mitigation/simulate, debounced.
  const reductions = useDebounced(sliders, 250);
  const anyReduction = Object.values(reductions).some((v) => (v ?? 0) > 0);
  const sim = useQuery({
    queryKey: ['simulate', id, reductions],
    queryFn: () => api.simulate({ incident_id: id, reductions }),
    enabled: anyReduction && !!inv,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
  });

  const optimise = useMutation({
    mutationFn: (which: 'a' | 'b') =>
      api
        .optimise({
          incident_id: id,
          budget_inr: which === 'a' ? budget : budgetB,
          max_lead_time_h: lead,
          objective: which === 'a' ? objective : objectiveB,
          // The person's edited assumptions apply to this run only (B: actions_override).
          ...(Object.keys(edits).length ? { actions_override: Object.entries(edits).map(([aid, e]) => ({ id: aid, ...e })) } : {}),
        })
        .then((p) => ({ which, p })),
    onSuccess: ({ which, p }) => {
      if (which === 'a') setPA(p);
      else setPB(p);
      setView(which);
    },
  });

  const approve = useMutation({
    mutationFn: () => api.approve(id, { portfolio_id: chosen!, note: note.trim() }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: qk.incident(id) });
      void qc.invalidateQueries({ queryKey: ['incidents'] });
      if (inv) void qc.invalidateQueries({ queryKey: qk.investigation(inv.id) });
      toast('Approved and assigned', { description: 'The reporter is drafting the action plan and the citizen alerts.' });
      navigate(`/incident/${id}`);
    },
  });

  // Seed the sliders once with the leading hypotheses at zero so the controls exist.
  useEffect(() => {
    if (hyps.length && !Object.keys(sliders).length) setSliders(Object.fromEntries(hyps.map((h) => [h.source, 0])));
  }, [hyps, sliders]);

  if (incident.isPending)
    return (
      <div className="grid gap-4 p-4 md:p-6" data-testid="state-loading">
        <Skeleton className="h-16 w-2/3" />
        <Skeleton className="h-20" />
        <div className="grid gap-4 xl:grid-cols-2">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      </div>
    );
  if (incident.isError) return <ErrorState className="p-6" error={incident.error} onRetry={() => void incident.refetch()} title="Could not load this incident" />;

  const inc = incident.data;
  const awaiting = inc.status === 'awaiting_approval';
  const approved = ['action_assigned', 'verifying', 'closed'].includes(inc.status);
  const shown = view === 'a' ? pA : view === 'b' ? pB : null;
  const scenario = shown ? shown.scenario : anyReduction ? sim.data : undefined;
  const scenarioLabel = shown ? `Portfolio ${view.toUpperCase()}` : 'Manual scenario';
  const manualCost = actions.filter((a) => selected.has(a.id)).reduce((t, a) => t + a.cost_inr, 0);
  const allPortfolios = [pA, pB, ...(inv?.portfolios ?? [])].filter(Boolean) as Portfolio[];
  const chosenP = allPortfolios.find((p) => p.id === chosen);

  const applySelected = () => {
    const next: Partial<Record<SourceCategory, number>> = {};
    for (const h of hyps) {
      const acting = actions.filter((a) => selected.has(a.id) && a.targets.includes(h.source));
      next[h.source] = Math.round((1 - acting.reduce((k, a) => k * (1 - mid(a)), 1)) * 100) / 100;
    }
    setSliders(next);
    setView('manual');
  };

  const verificationState = verification.isPending ? 'loading' : verification.isError ? (verification.error instanceof ApiRequestError && verification.error.status === 404 ? 'none' : 'error') : 'ok';

  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader
        title={`${t('page.mitigation')} · ${wardName(inc.ward_id)}`}
        description={`${POLLUTANT_LABEL[inc.pollutant]} ${inc.kind}, peak ${fmt(inc.peak_value)} µg/m³. Weigh actions against the budget, then approve one portfolio.`}
        actions={
          <Link to={`/incident/${id}`} className="text-text-2 hover:text-text text-[14px]">
            Back to the investigation
          </Link>
        }
      />
      {approved && (
        <div role="status" className="bg-surface-2 mb-4 rounded-[10px] px-3 py-2 text-[14px]">
          A portfolio is approved and its actions are assigned. You can still explore scenarios.{' '}
          <Link className="text-accent hover:underline" to="/incidents">
            Open Incident Command
          </Link>
        </div>
      )}

      {!inv || !hyps.length ? (
        <EmptyState
          title="No ranked sources yet"
          body="Scenarios need the investigation's probable sources. Come back when source attribution has finished."
          action={
            <Button asChild variant="outline" size="sm">
              <Link to={`/incident/${id}`}>Open the investigation</Link>
            </Button>
          }
        />
      ) : (
        <>
          {/* Budget on top */}
          <section aria-label="Budget and optimiser" className="bg-surface mb-4 flex flex-wrap items-end gap-4 rounded-[18px] p-4">
            <label className="grid gap-1 text-[13px]">
              <span className="text-text-2">Budget</span>
              <span className="flex items-center gap-2">
                <input type="range" min={50000} max={1500000} step={25000} value={budget} onChange={(e) => setBudget(Number(e.target.value))} className="accent-accent w-40" aria-label="Budget in rupees" />
                <input
                  type="number"
                  value={budget}
                  min={0}
                  step={25000}
                  onChange={(e) => setBudget(Math.max(0, Number(e.target.value)))}
                  className="tabular bg-bg border-line h-10 w-32 rounded-[10px] border px-2 text-right md:h-8"
                  data-testid="budget-input"
                  aria-label="Budget in rupees (number)"
                />
              </span>
            </label>
            <label className="grid gap-1 text-[13px]">
              <span className="text-text-2">Max lead time</span>
              <select value={lead} onChange={(e) => setLead(Number(e.target.value))} className="bg-bg border-line h-10 rounded-[10px] border px-2 md:h-8" data-testid="lead-input">
                {[1, 2, 3, 4, 6, 12, 24].map((h) => (
                  <option key={h} value={h}>
                    {h} h
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-[13px]">
              <span className="text-text-2">Objective</span>
              <select value={objective} onChange={(e) => setObjective(e.target.value as Objective)} className="bg-bg border-line h-10 rounded-[10px] border px-2 md:h-8">
                <option value="reduction">{objectiveLabel('reduction')}</option>
                <option value="protected_exposure">{objectiveLabel('protected_exposure')}</option>
              </select>
            </label>
            <Button variant="secondary" onClick={() => optimise.mutate('a')} disabled={optimise.isPending || budget <= 0} data-testid="run-optimiser">
              {optimise.isPending && optimise.variables === 'a' ? 'Optimising…' : t('action.run_optimiser')}
            </Button>
            <p className="text-text-2 basis-full text-[12px]" data-testid="optimiser-basis">
              {Object.keys(edits).length
                ? `The optimiser uses your ${Object.keys(edits).length} edited assumption${Object.keys(edits).length === 1 ? '' : 's'} for this run; the catalogue itself is unchanged.`
                : 'The optimiser uses the catalogue assumptions. Edit any action below and the next run uses your values.'}
            </p>
            {optimise.isError && (
              <p role="alert" className="bg-surface-2 basis-full rounded-[10px] px-3 py-2 text-[13px]" data-testid="optimiser-error">
                {errorMessage(optimise.error)}
              </p>
            )}
          </section>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            {/* Left: sources and actions */}
            <div className="grid min-w-0 content-start gap-4">
              <section aria-labelledby="src-title" className="bg-surface rounded-[18px] p-4">
                <h2 id="src-title" className="text-[20px] leading-7 font-semibold">
                  Reduce each probable source
                </h2>
                <p className="text-text-2 text-[13px]">Share of each source you assume the actions remove. Contribution ranges come from the investigation.</p>
                <ul className="mt-3 grid gap-4" data-testid="source-sliders">
                  {hyps.map((h) => (
                    <li key={h.source} className="grid gap-1">
                      <div className="flex items-baseline justify-between gap-3 text-[14px]">
                        <label htmlFor={`sl-${h.source}`}>{SOURCE_LABEL[h.source]}</label>
                        <span className="tabular">{Math.round((sliders[h.source] ?? 0) * 100)} % removed</span>
                      </div>
                      <input
                        id={`sl-${h.source}`}
                        type="range"
                        min={0}
                        max={100}
                        step={5}
                        value={Math.round((sliders[h.source] ?? 0) * 100)}
                        onChange={(e) => {
                          setSliders((s) => ({ ...s, [h.source]: Number(e.target.value) / 100 }));
                          setView('manual');
                        }}
                        className="accent-accent h-6 w-full"
                        data-testid={`slider-${h.source}`}
                      />
                      <RangeBar low={h.contribution_low} high={h.contribution_high} label={`${SOURCE_LABEL[h.source]} contribution`} emphasis={h.rank === 1} />
                    </li>
                  ))}
                </ul>
              </section>

              <section aria-labelledby="act-title" className="bg-surface min-w-0 rounded-[18px] p-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 id="act-title" className="text-[20px] leading-7 font-semibold">
                    Actions
                  </h2>
                  <span className="text-text-2 text-[13px]">
                    {selected.size} selected · <span className="tabular">{fmtInr(manualCost)}</span>
                    {manualCost > budget && <span className="text-text"> · over budget</span>}
                  </span>
                </div>
                <QueryView query={actionsQ} isEmpty={(d) => !d.length} empty={<EmptyState title="The action catalogue is empty" />}>
                  {() => (
                    <>
                      <ActionTable
                        actions={actionsQ.data!}
                        edits={edits}
                        onEdit={(aid, e) =>
                          setEdits((all) => {
                            const next = { ...all };
                            if (e) next[aid] = e;
                            else delete next[aid];
                            return next;
                          })
                        }
                        selected={selected}
                        onToggle={(aid) =>
                          setSelected((s) => {
                            const n = new Set(s);
                            if (n.has(aid)) n.delete(aid);
                            else n.add(aid);
                            return n;
                          })
                        }
                        inPortfolio={shown ? new Set(shown.actions) : undefined}
                      />
                      <Button variant="outline" size="sm" className="mt-3" onClick={applySelected} disabled={!selected.size} data-testid="use-selected">
                        Set sliders from selected actions
                      </Button>
                    </>
                  )}
                </QueryView>
              </section>
            </div>

            {/* Right: scenario, outputs, portfolios, approval */}
            <div className="grid min-w-0 content-start gap-4">
              <section aria-labelledby="sc-title" className="bg-surface rounded-[18px] p-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 id="sc-title" className="text-[20px] leading-7 font-semibold">
                    Scenario
                  </h2>
                  <div role="radiogroup" aria-label="Scenario shown" className="bg-surface-2 inline-flex rounded-[10px] p-0.5 text-[13px]">
                    {(['manual', 'a', 'b'] as const).map((v) => {
                      const disabled = (v === 'a' && !pA) || (v === 'b' && !pB);
                      return (
                        <button
                          key={v}
                          type="button"
                          role="radio"
                          aria-checked={view === v}
                          disabled={disabled}
                          onClick={() => setView(v)}
                          className={cn('min-h-11 rounded-[5px] px-2.5 disabled:opacity-40 md:min-h-7', view === v ? 'bg-surface text-text' : 'text-text-2 hover:text-text')}
                        >
                          {v === 'manual' ? 'Manual' : `Portfolio ${v.toUpperCase()}`}
                        </button>
                      );
                    })}
                  </div>
                </div>
                {inv.forecast?.points.length ? (
                  <div className="mt-3">
                    <Suspense fallback={<Skeleton className="h-[240px] md:h-[280px]" />}>
                      <ScenarioChart baseline={inv.forecast.points} scenario={scenario?.forecast_impact.length ? scenario.forecast_impact : undefined} scenarioKey={shown?.id ?? JSON.stringify(reductions)} />
                    </Suspense>
                  </div>
                ) : (
                  <EmptyState title="No forecast to compare against" body="The investigation has no forecast for this ward yet." />
                )}
                {sim.isError && view === 'manual' && <ErrorState error={sim.error} onRetry={() => void sim.refetch()} title="Could not simulate this scenario" />}
              </section>

              <Outputs scenario={scenario} scenarioLabel={scenarioLabel} verification={verification.data} verificationState={verificationState} />

              {scenario && (
                <details className="text-text-2 text-[13px]">
                  <summary className="hover:text-text min-h-9 cursor-pointer">Assumptions behind these numbers ({scenario.assumptions.length})</summary>
                  <ul className="mt-1 grid list-disc gap-1 pl-5">
                    {scenario.assumptions.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </details>
              )}

              {(pA || pB) && (
                <section aria-labelledby="pf-title" className="bg-surface grid gap-3 rounded-[18px] p-4" data-testid="portfolios">
                  <h2 id="pf-title" className="text-[20px] leading-7 font-semibold">
                    Portfolios
                  </h2>
                  {pA && <PortfolioCard p={pA} actions={actions} label="Portfolio A" chosen={chosen === pA.id} canChoose={awaiting} onChoose={() => setChosen(pA.id)} />}
                  {pB && <PortfolioCard p={pB} actions={actions} label="Portfolio B" chosen={chosen === pB.id} canChoose={awaiting} onChoose={() => setChosen(pB.id)} />}
                  <div className="border-line grid gap-2 border-t pt-3">
                    <h3 className="text-[14px] font-medium">Compare with another budget or objective</h3>
                    <div className="flex flex-wrap items-end gap-3">
                      <label className="grid gap-1 text-[13px]">
                        <span className="text-text-2">Budget B</span>
                        <input
                          type="number"
                          value={budgetB}
                          min={0}
                          step={25000}
                          onChange={(e) => setBudgetB(Math.max(0, Number(e.target.value)))}
                          className="tabular bg-bg border-line h-10 w-32 rounded-[10px] border px-2 text-right md:h-8"
                          data-testid="budget-b"
                        />
                      </label>
                      <label className="grid gap-1 text-[13px]">
                        <span className="text-text-2">Objective B</span>
                        <select value={objectiveB} onChange={(e) => setObjectiveB(e.target.value as Objective)} className="bg-bg border-line h-10 rounded-[10px] border px-2 md:h-8">
                          <option value="reduction">{objectiveLabel('reduction')}</option>
                          <option value="protected_exposure">{objectiveLabel('protected_exposure')}</option>
                        </select>
                      </label>
                      <Button variant="secondary" size="sm" onClick={() => optimise.mutate('b')} disabled={optimise.isPending || budgetB <= 0} data-testid="run-compare">
                        {optimise.isPending && optimise.variables === 'b' ? 'Optimising…' : 'Compare'}
                      </Button>
                    </div>
                    {pA && pB && <CompareTable a={pA} b={pB} actions={actions} />}
                  </div>
                </section>
              )}

              {/* C6: approval */}
              <section aria-labelledby="ap-title" className="bg-surface rounded-[18px] p-4" data-testid="approval">
                <h2 id="ap-title" className="text-[20px] leading-7 font-semibold">
                  Approve
                </h2>
                {!awaiting ? (
                  <p className="text-text-2 mt-1 text-[14px]">{approved ? 'Already approved.' : 'Approval opens when the investigation is waiting for you.'}</p>
                ) : !chosenP ? (
                  <p className="text-text-2 mt-1 text-[14px]">Run the optimiser and choose a portfolio. Nothing reaches departments or citizens until you approve.</p>
                ) : (
                  <form
                    className="mt-2 grid gap-3"
                    onSubmit={(e) => {
                      e.preventDefault();
                      approve.mutate();
                    }}
                  >
                    <p className="text-[14px]">
                      {chosenP.actions.length} actions · <span className="tabular">{fmtInr(chosenP.total_cost_inr)}</span> · cuts{' '}
                      <span className="tabular">
                        {fmt(chosenP.scenario.immediate.low)}–{fmt(chosenP.scenario.immediate.high)}
                      </span>{' '}
                      µg/m³ under assumptions
                    </p>
                    <label className="grid gap-1 text-[13px]">
                      <span>Note for the record (optional)</span>
                      <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} className="bg-bg border-line rounded-[10px] border p-2 text-[14px]" data-testid="approve-note" />
                    </label>
                    {approve.isError && (
                      <p role="alert" className="bg-surface-2 rounded-[10px] px-3 py-2 text-[13px]">
                        Not approved. {errorMessage(approve.error)}
                      </p>
                    )}
                    <Button type="submit" variant="primary" disabled={approve.isPending} data-testid="approve-assign" className="justify-self-start">
                      {approve.isPending ? 'Approving…' : approve.isError ? 'Retry approval' : t('action.approve_assign')}
                    </Button>
                  </form>
                )}
              </section>
            </div>
          </div>
        </>
      )}
    </PageTransition>
  );
}
