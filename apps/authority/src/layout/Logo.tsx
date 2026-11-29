import { cn } from '@/lib/utils';

/** VayuNetra mark: an eye whose iris is an AQI-good dot. Links to the main page (the citizen landing at `/`,
 * outside this app's /authority/ base, so a plain anchor rather than a router Link). */
export function Logo({ showName = true, className }: { showName?: boolean; className?: string }) {
  return (
    <a href="/" aria-label={showName ? undefined : 'VayuNetra'} data-testid="logo-home" className={cn('inline-flex items-center gap-2 rounded-[10px] transition-opacity hover:opacity-80', className)}>
      <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
        <path d="M4 16c3.4-5.6 7.3-8.5 12-8.5S24.6 10.4 28 16c-3.4 5.6-7.3 8.5-12 8.5S7.4 21.6 4 16z" fill="none" stroke="var(--text)" strokeWidth="2" />
        <circle cx="16" cy="16" r="4.2" fill="var(--aqi-satisfactory)" />
      </svg>
      {showName && (
        <span className="leading-tight">
          <span className="font-display block text-[17px] font-semibold">VayuNetra</span>
          <span className="text-text-2 block text-[12px]">Authority</span>
        </span>
      )}
    </a>
  );
}
