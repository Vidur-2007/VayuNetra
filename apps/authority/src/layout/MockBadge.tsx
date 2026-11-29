// §8.3: small "mock data" badge — always in mock mode, and in hybrid once any call has fallen back.
import { useState } from 'react';
import { API_MODE, useMockFallbacks } from '@/lib/api/client';

export function MockBadge() {
  const { count, paths } = useMockFallbacks();
  const [open, setOpen] = useState(false);
  if (API_MODE === 'live' || (API_MODE === 'hybrid' && count === 0)) return null;
  const label = API_MODE === 'mock' ? 'Mock data' : `Mock data · ${count} fallback${count === 1 ? '' : 's'}`;
  return (
    <div className="fixed right-3 bottom-3 z-40" data-testid="mock-badge">
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="bg-surface-2 text-text-2 hover:text-text h-8 rounded-[10px] px-2.5 text-[12px]">
        ◇ {label}
      </button>
      {open && count > 0 && (
        <ul className="bg-surface-2 absolute right-0 bottom-10 max-h-60 w-72 overflow-auto rounded-[18px] p-2 text-[12px]">
          {Object.entries(paths).map(([p, n]) => (
            <li key={p} className="tabular flex justify-between gap-2 py-0.5">
              <span className="truncate">{p}</span>
              <span>{n}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
