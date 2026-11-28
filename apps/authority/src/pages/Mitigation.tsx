// Mitigation Studio (C5 adds sliders, scenario chart, optimiser and compare). P0: incident context + the action
// catalogue with its assumed effects and costs, clearly marked as assumptions.
import { useParams } from 'react-router';
import { PageHeader, PageTransition } from '@/components/PageTransition';
import { RangeBar } from '@/components/RangeBar';
import { EmptyState, QueryView } from '@/components/StateViews';
import { useActions } from '@/lib/api/hooks';
import { fmtInr, humanize } from '@/lib/format';

export default function Mitigation() {
  const { incidentId } = useParams();
  const actions = useActions();
  return (
    <PageTransition className="p-4 md:p-6">
      <PageHeader
        title="Mitigation Studio"
        description={incidentId ? `Plan actions for incident ${incidentId} within a budget and lead time.` : 'Plan actions for an incident within a budget and lead time.'}
      />
      <section className="bg-surface overflow-x-auto rounded-[10px] p-4" aria-label="Action catalogue">
        <h2 className="text-[20px] leading-7 font-semibold">Actions</h2>
        <p className="text-text-2 text-[13px]">Effects and costs are assumptions, not measurements.</p>
        <QueryView query={actions} isEmpty={(d) => !d.length} empty={<EmptyState title="No actions in the catalogue" />}>
          {(rows) => (
            <table className="mt-3 w-full min-w-[640px] text-left text-[14px]" data-testid="actions-table">
              <thead className="text-text-2 border-line border-b text-[13px]">
                <tr>
                  <th className="py-2 pr-3 font-normal">Action</th>
                  <th className="py-2 pr-3 font-normal">Targets</th>
                  <th className="w-56 py-2 pr-3 font-normal">Effect on targeted share</th>
                  <th className="py-2 pr-3 text-right font-normal">Cost</th>
                  <th className="py-2 text-right font-normal">Lead time</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={a.id} className="border-line border-b last:border-0">
                    <td className="py-2 pr-3">
                      {a.name}
                      <span className="text-text-2 block text-[12px]">{a.department} · assumption</span>
                    </td>
                    <td className="text-text-2 py-2 pr-3 text-[13px]">{a.targets.map(humanize).join(', ') || '–'}</td>
                    <td className="py-2 pr-3">
                      <RangeBar low={a.effect_low * 100} high={a.effect_high * 100} label={a.name} />
                    </td>
                    <td className="tabular py-2 pr-3 text-right">{fmtInr(a.cost_inr)}</td>
                    <td className="tabular py-2 text-right">{a.lead_time_h} h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </QueryView>
      </section>
    </PageTransition>
  );
}
