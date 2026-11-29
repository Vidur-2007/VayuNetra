// Incident progress rail (Zeigarnik, §12.3): detected → investigated → approved → acting → verified.
import type { IncidentStatus } from '@/contract/types';
import { cn } from '@/lib/utils';

export const RAIL = ['Detected', 'Investigated', 'Approved', 'Acting', 'Verified'] as const;
const STAGE: Record<IncidentStatus, number> = { detected: 0, investigating: 0, awaiting_approval: 1, action_assigned: 3, verifying: 3, closed: 4, dismissed: -1 };

export function ProgressRail({ status, labelled = false }: { status: IncidentStatus; labelled?: boolean }) {
  const stage = STAGE[status];
  if (stage < 0) return <span className="text-text-2 text-[13px]">Dismissed</span>;
  return (
    <div>
      <ol className="flex items-center gap-1" aria-label={`Progress: ${RAIL[stage]}`} data-testid="progress-rail" data-stage={stage}>
        {RAIL.map((r, i) => (
          <li key={r} title={r} className={cn('h-1.5 w-6 rounded-[2px]', labelled && 'w-auto flex-1', i <= stage ? 'bg-text' : 'bg-line')}>
            <span className="sr-only">
              {r}
              {i <= stage ? ' done' : ''}
            </span>
          </li>
        ))}
      </ol>
      {labelled && (
        <ol aria-hidden className="text-text-2 mt-1 flex gap-1 text-[12px]">
          {RAIL.map((r, i) => (
            <li key={r} className={cn('flex-1', i <= stage && 'text-text')}>
              {r}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
