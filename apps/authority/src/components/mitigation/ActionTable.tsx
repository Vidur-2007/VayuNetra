// Action catalogue (C5): every effect and cost is an assumption the person can edit. Edited values are marked
// and can be reset. Selected actions can drive the manual scenario.
import type { Action } from '@/contract/types';
import { humanize } from '@/lib/format';
import { SOURCE_LABEL } from '@/lib/sources';
import { cn } from '@/lib/utils';

export interface ActionEdit {
  effect_low: number;
  effect_high: number;
  cost_inr: number;
}

/** Catalogue values with the person's edits applied. */
export const applyEdits = (a: Action, e?: Partial<ActionEdit>): Action => ({ ...a, ...e });

interface Props {
  actions: Action[];
  edits: Record<string, Partial<ActionEdit>>;
  onEdit: (id: string, e: Partial<ActionEdit> | null) => void;
  selected: Set<string>;
  onToggle: (id: string) => void;
  /** Actions in the portfolio currently shown (highlighted). */
  inPortfolio?: Set<string>;
}

function NumField({ label, value, onChange, min, max, step, suffix, testId }: { label: string; value: number; onChange: (v: number) => void; min: number; max: number; step: number; suffix: string; testId?: string }) {
  return (
    <label className="inline-flex items-center gap-1">
      <span className="sr-only">{label}</span>
      <input
        type="number"
        inputMode="decimal"
        value={Number.isFinite(value) ? value : ''}
        min={min}
        max={max}
        step={step}
        onChange={(e) => {
          const v = Number(e.target.value);
          if (Number.isFinite(v)) onChange(Math.min(max, Math.max(min, v)));
        }}
        className={cn('tabular bg-bg border-line h-10 rounded-[10px] border px-2 text-right text-[14px] md:h-8', suffix === '₹' ? 'w-24' : 'w-14')}
        data-testid={testId}
      />
      <span className="text-text-2 text-[12px]">{suffix}</span>
    </label>
  );
}

export function ActionTable({ actions, edits, onEdit, selected, onToggle, inPortfolio }: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-left text-[14px]" data-testid="actions-table">
        <caption className="text-text-2 pb-2 text-left text-[13px]">
          Every effect and cost below is an assumption from the action catalogue. Edit any of them; edited values are marked.
        </caption>
        <thead className="text-text-2 border-line border-b text-[13px]">
          <tr>
            <th className="w-10 py-2 font-normal">
              <span className="sr-only">Use in manual scenario</span>
            </th>
            <th className="py-2 pr-3 font-normal">Action</th>
            <th className="py-2 pr-3 font-normal">Effect (assumed)</th>
            <th className="py-2 pr-3 text-right font-normal">Cost (assumed)</th>
            <th className="py-2 text-right font-normal whitespace-nowrap">Lead</th>
          </tr>
        </thead>
        <tbody>
          {actions.map((raw) => {
            const e = edits[raw.id];
            const a = applyEdits(raw, e);
            const edited = !!e && Object.keys(e).length > 0;
            return (
              <tr key={a.id} className={cn('border-line border-b align-top last:border-0', inPortfolio?.has(a.id) && 'bg-surface-2/60')} data-testid={`action-${a.id}`}>
                <td className="py-2.5">
                  <input type="checkbox" checked={selected.has(a.id)} onChange={() => onToggle(a.id)} className="accent-accent size-4" aria-label={`Use ${a.name} in the manual scenario`} />
                </td>
                <td className="py-2.5 pr-3">
                  <span className="block">{a.name}</span>
                  <span className="text-text-2 block text-[12px]">
                    {a.department} · {a.targets.length ? a.targets.map((t) => SOURCE_LABEL[t] ?? humanize(t)).join(', ') : 'exposure only'}
                    {inPortfolio?.has(a.id) && ' · in portfolio'}
                  </span>
                  {a.note && (
                    <details className="mt-0.5">
                      <summary className="text-text-2 hover:text-text inline-flex min-h-11 cursor-pointer items-center text-[12px] md:min-h-7">Basis</summary>
                      <p className="text-text-2 max-w-md text-[12px] leading-4">{a.note}</p>
                    </details>
                  )}
                </td>
                <td className="py-2.5 pr-3">
                  <span className="inline-flex flex-nowrap items-center gap-1">
                    <NumField label={`${a.name} lowest effect`} value={Math.round(a.effect_low * 100)} min={0} max={100} step={1} suffix="–" onChange={(v) => onEdit(a.id, { ...e, effect_low: Math.min(v / 100, a.effect_high) })} testId={`effect-low-${a.id}`} />
                    <NumField label={`${a.name} highest effect`} value={Math.round(a.effect_high * 100)} min={0} max={100} step={1} suffix="%" onChange={(v) => onEdit(a.id, { ...e, effect_high: Math.max(v / 100, a.effect_low) })} />
                  </span>
                </td>
                <td className="py-2.5 pr-3 text-right">
                  <NumField label={`${a.name} cost in rupees`} value={a.cost_inr} min={0} max={10_000_000} step={5000} suffix="₹" onChange={(v) => onEdit(a.id, { ...e, cost_inr: v })} testId={`cost-${a.id}`} />
                </td>
                <td className="tabular py-2.5 text-right">
                  {a.lead_time_h} h
                  <span className="text-text-2 block text-[12px]">
                    {edited && (
                      <button type="button" className="hover:text-text min-h-11 whitespace-nowrap md:min-h-7 underline-offset-2 hover:underline" onClick={() => onEdit(a.id, null)}>
                        Edited · reset
                      </button>
                    )}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
