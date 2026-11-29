// Layer toggles (C1) — left rail on the map (§12.8). Each row shows its own loading, error+retry, empty or count.
import { useState } from 'react';
import { Layers, RotateCw, X } from 'lucide-react';
import { cn } from '@/lib/utils';
import { LAYERS, type LayerId, type LayerStatus } from './layers';

interface Props {
  visible: Record<LayerId, boolean>;
  status: Partial<Record<LayerId, LayerStatus>>;
  onToggle: (id: LayerId, on: boolean) => void;
}

function StatusText({ s, on }: { s?: LayerStatus; on: boolean }) {
  if (!on) return null;
  if (s?.error)
    return (
      <button type="button" onClick={s.retry} className="text-text inline-flex min-h-8 items-center gap-1 text-[12px] underline-offset-2 hover:underline">
        <RotateCw className="size-3" aria-hidden />
        Failed · Retry
      </button>
    );
  if (s?.loading) return <span className="text-text-2 text-[12px]">Loading…</span>;
  if (s?.note) return <span className="text-text-2 text-[12px]">{s.note}</span>;
  if (s?.count !== undefined) return <span className="tabular text-text-2 text-[12px]">{s.count === 0 ? 'None' : s.count}</span>;
  return null;
}

function Rows({ visible, status, onToggle }: Props) {
  return (
    <ul className="grid gap-0.5" data-testid="layer-list">
      {LAYERS.map((l) => {
        const on = visible[l.id];
        const s = status[l.id];
        return (
          <li key={l.id} className="flex min-h-11 items-center gap-3 rounded-[10px] px-2 lg:min-h-9">
            <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3">
              <input
                type="checkbox"
                checked={on}
                onChange={(e) => onToggle(l.id, e.target.checked)}
                className="accent-accent size-4 shrink-0"
                data-testid={`layer-${l.id}`}
              />
              <span aria-hidden className="text-text-2 w-3 shrink-0 text-center text-[12px]">
                {l.glyph}
              </span>
              <span className="min-w-0" title={l.hint}>
                <span className="block truncate text-[14px] leading-5">{l.label}</span>
                <span className="text-text-2 block truncate text-[12px] leading-4 lg:hidden">{l.hint}</span>
              </span>
            </label>
            <StatusText s={s} on={on} />
          </li>
        );
      })}
    </ul>
  );
}

export function LayerPanel(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <>
      {/* Desktop: always-open rail */}
      <section aria-label="Map layers" className="bg-surface absolute top-3 left-3 z-[500] hidden max-h-[calc(100%-8.5rem)] w-64 overflow-y-auto rounded-[18px] p-2 lg:block">
        <h2 className="px-2 pt-1 pb-2 text-[14px] font-medium">Layers</h2>
        <Rows {...props} />
      </section>
      {/* Mobile: one button, panel on demand */}
      <div className="pointer-events-none absolute inset-x-3 top-3 bottom-16 z-[500] flex flex-col items-start lg:hidden">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="bg-surface text-text pointer-events-auto inline-flex h-11 shrink-0 items-center gap-2 rounded-[10px] px-3 text-[14px]"
          data-testid="layers-toggle"
        >
          {open ? <X className="size-4" aria-hidden /> : <Layers className="size-4" aria-hidden />}
          Layers
        </button>
        <section aria-label="Map layers" className={cn('bg-surface pointer-events-auto mt-2 min-h-0 w-[min(18rem,100%)] overflow-y-auto overscroll-contain rounded-[18px] p-2', !open && 'hidden')}>
          <Rows {...props} />
        </section>
      </div>
    </>
  );
}
