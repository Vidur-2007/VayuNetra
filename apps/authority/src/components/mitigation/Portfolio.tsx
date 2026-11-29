// Portfolio card, side-by-side comparison and the three separately labelled outputs (C5).
import type { Action, Portfolio as PortfolioT, ScenarioResult, Verification } from '@/contract/types';
import { bandFor } from '@/lib/naqi';
import { OriginBadge } from '@/components/OriginBadge';
import { Button } from '@/components/ui/button';
import { fmt, fmtInr } from '@/lib/format';
import { cn } from '@/lib/utils';

const OBJECTIVE: Record<PortfolioT['objective'], string> = { reduction: 'Largest PM2.5 reduction', protected_exposure: 'Most people protected soonest' };
export const objectiveLabel = (o: PortfolioT['objective']) => OBJECTIVE[o];

export function maxLead(p: PortfolioT, actions: Action[]) {
  return p.actions.reduce((m, id) => Math.max(m, actions.find((a) => a.id === id)?.lead_time_h ?? 0), 0);
}

export function PortfolioCard({
  p,
  actions,
  chosen,
  onChoose,
  canChoose,
  label,
}: {
  p: PortfolioT;
  actions: Action[];
  chosen: boolean;
  onChoose: () => void;
  canChoose: boolean;
  label: string;
}) {
  const name = (id: string) => actions.find((a) => a.id === id)?.name ?? id;
  const mid = (p.scenario.immediate.low + p.scenario.immediate.high) / 2;
  return (
    <article className={cn('bg-surface-2 rounded-[18px] p-4', chosen && 'outline-accent outline-2')} data-testid="portfolio-card" aria-label={label}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-[16px] font-semibold">{label}</h3>
        <span className="text-text-2 text-[12px]">
          {p.method === 'lp' ? 'Linear programme' : 'Greedy'} · {objectiveLabel(p.objective)}
          {p.id.endsWith('_edited') && ' · uses your edited assumptions'}
        </span>
      </div>
      <p className="mt-2 text-[14px]">
        Cuts PM2.5 by <span className="tabular text-[20px]">{fmt(p.scenario.immediate.low)}–{fmt(p.scenario.immediate.high)}</span> µg/m³
        <span className="text-text-2"> (estimate, under assumptions)</span>
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-[13px] sm:grid-cols-4">
        <div>
          <dt className="text-text-2">Cost</dt>
          <dd className="tabular">{fmtInr(p.total_cost_inr)}</dd>
        </div>
        <div>
          <dt className="text-text-2">Budget</dt>
          <dd className="tabular">{fmtInr(p.budget_inr)}</dd>
        </div>
        <div>
          <dt className="text-text-2">Slowest action</dt>
          <dd className="tabular">{maxLead(p, actions)} h</dd>
        </div>
        <div>
          <dt className="text-text-2">NAQI after</dt>
          <dd className="tabular">
            {p.scenario.naqi_after.low}–{p.scenario.naqi_after.high}
          </dd>
        </div>
      </dl>
      <ol className="mt-3 grid gap-1 text-[13px]">
        {p.actions.map((id) => {
          const pa = p.scenario.per_action.find((x) => x.action_id === id);
          return (
            <li key={id} className="flex justify-between gap-3">
              <span>{name(id)}</span>
              {pa && (
                <span className="tabular text-text-2 shrink-0">
                  {fmt(pa.low)}–{fmt(pa.high)} µg/m³
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {p.greedy_comparison && (
        <p className="text-text-2 mt-3 text-[13px]" data-testid="greedy-comparison">
          A simple greedy pick ({p.greedy_comparison.actions.length} actions) would cut about <span className="tabular">{fmt(p.greedy_comparison.reduction_mid)}</span> µg/m³; this
          portfolio's midpoint is <span className="tabular">{fmt(mid)}</span> µg/m³.
        </p>
      )}
      <Button variant={chosen ? 'secondary' : 'outline'} size="sm" className="mt-3" onClick={onChoose} disabled={!canChoose} data-testid="choose-portfolio">
        {chosen ? 'Chosen' : 'Choose this portfolio'}
      </Button>
    </article>
  );
}

export function CompareTable({ a, b, actions }: { a: PortfolioT; b: PortfolioT; actions: Action[] }) {
  const rows: [string, (p: PortfolioT) => React.ReactNode][] = [
    ['Budget', (p) => <span className="tabular">{fmtInr(p.budget_inr)}</span>],
    ['Objective', (p) => objectiveLabel(p.objective)],
    ['Reduction (immediate)', (p) => <span className="tabular">{fmt(p.scenario.immediate.low)}–{fmt(p.scenario.immediate.high)} µg/m³</span>],
    ['NAQI after (protected exposure)', (p) => <span className="tabular">{p.scenario.naqi_after.low}–{p.scenario.naqi_after.high}</span>],
    ['Cost', (p) => <span className="tabular">{fmtInr(p.total_cost_inr)}</span>],
    ['Slowest action', (p) => <span className="tabular">{maxLead(p, actions)} h</span>],
    ['Uncertainty (range width)', (p) => <span className="tabular">±{fmt((p.scenario.immediate.high - p.scenario.immediate.low) / 2)} µg/m³</span>],
    ['Actions', (p) => <span className="tabular">{p.actions.length}</span>],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[480px] text-[14px]" data-testid="compare-table">
        <thead className="text-text-2 border-line border-b text-[13px]">
          <tr>
            <th className="py-2 text-left font-normal">
              <span className="sr-only">Measure</span>
            </th>
            <th className="py-2 text-right font-normal">Portfolio A</th>
            <th className="py-2 text-right font-normal">Portfolio B</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, f]) => (
            <tr key={label} className="border-line border-b last:border-0">
              <th scope="row" className="text-text-2 py-2 text-left text-[13px] font-normal">
                {label}
              </th>
              <td className="py-2 text-right">{f(a)}</td>
              <td className="py-2 text-right">{f(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The three outputs, always labelled separately (spec C5). */
export function Outputs({ scenario, scenarioLabel, verification, verificationState }: { scenario?: ScenarioResult; scenarioLabel: string; verification?: Verification; verificationState: 'loading' | 'none' | 'error' | 'ok' }) {
  return (
    <div className="grid gap-3 md:grid-cols-3" data-testid="outputs">
      <section className="bg-surface-2 rounded-[18px] p-3" aria-labelledby="out-1">
        <h3 id="out-1" className="text-[13px] font-medium">
          1 · Estimated immediate impact
        </h3>
        <p className="text-text-2 text-[12px]">{scenarioLabel} · under assumptions</p>
        {scenario ? (
          <>
            <p className="mt-2">
              <span className="tabular text-[22px]" data-testid="immediate-range">
                {fmt(scenario.immediate.low)}–{fmt(scenario.immediate.high)}
              </span>{' '}
              µg/m³ less PM2.5
            </p>
            <p className="text-text-2 mt-1 text-[12px]">
              from <span className="tabular">{fmt(scenario.baseline_pm25)}</span> µg/m³ · NAQI after <span className="tabular">{scenario.naqi_after.low}–{scenario.naqi_after.high}</span> ({bandFor(scenario.naqi_after.high).label})
            </p>
          </>
        ) : (
          <p className="text-text-2 mt-2 text-[13px]">Choose actions, move a slider or run the optimiser.</p>
        )}
      </section>
      <section className="bg-surface-2 rounded-[18px] p-3" aria-labelledby="out-2">
        <h3 id="out-2" className="text-[13px] font-medium">
          2 · Forecast under assumptions
        </h3>
        <p className="text-text-2 text-[12px]">Next 24 h with the actions applied after their lead times</p>
        {scenario?.forecast_impact.length ? (
          <p className="mt-2 text-[14px]">
            Peak <span className="tabular text-[22px]">{fmt(Math.max(...scenario.forecast_impact.map((p) => p.p50)))}</span> µg/m³
            <span className="text-text-2 block text-[12px]">See the chart. {scenario.assumptions.length} assumptions listed below.</span>
          </p>
        ) : (
          <p className="text-text-2 mt-2 text-[13px]">Appears with a scenario.</p>
        )}
      </section>
      <section className="bg-surface-2 rounded-[18px] p-3" aria-labelledby="out-3" data-testid="observed-output">
        <h3 id="out-3" className="text-[13px] font-medium">
          3 · Observed after action
        </h3>
        <p className="text-text-2 text-[12px]">Measured, not modelled · difference-in-differences</p>
        {verificationState === 'ok' && verification ? (
          <>
            <p className="mt-2">
              <span className="tabular text-[22px]">{fmt(verification.effect, 1)}</span> µg/m³
            </p>
            <p className="text-text-2 text-[12px]">
              95 % CI <span className="tabular">{fmt(verification.ci_low, 1)} to {fmt(verification.ci_high, 1)}</span> · <OriginBadge origin={verification.provenance.origin} />
            </p>
          </>
        ) : (
          <p className="text-text-2 mt-2 text-[13px]">
            {verificationState === 'loading' ? 'Checking…' : verificationState === 'error' ? 'Could not load the verification.' : 'Not yet. It appears once actions have run and post-action readings arrive.'}
          </p>
        )}
      </section>
    </div>
  );
}
