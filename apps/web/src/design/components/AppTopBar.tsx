// Citizen app top bar (/app/*): the VayuNetra mark links back to the main page, plus the app's own sections.
import { ArrowLeft } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink } from 'react-router';
import { cn } from '@/lib/utils';

const SECTIONS = [
  { to: '/app', key: 'nav.my_air', end: true },
  { to: '/app/alerts', key: 'nav.alerts', end: false },
  { to: '/app/report', key: 'nav.report', end: false },
] as const;

export function AppTopBar() {
  const { t } = useTranslation();
  return (
    <header className="bg-bg/90 sticky top-0 z-40 border-border border-b backdrop-blur">
      <div className="mx-auto flex max-w-2xl items-center gap-2 px-4 py-2 sm:px-6">
        <Link
          to="/"
          data-testid="app-home"
          className="text-text hover:bg-surface-2 touch-target -ml-2 inline-flex items-center gap-2 shrink-0 rounded-[10px] px-2 text-sm font-medium"
        >
          <ArrowLeft className="size-4 shrink-0" aria-hidden />
          <span className="font-semibold">VayuNetra</span>
          <span className="sr-only">· {t('nav.landing')}</span>
        </Link>
        <nav aria-label="VayuNetra" className="ml-auto flex items-center gap-1 overflow-x-auto">
          {SECTIONS.map((s) => (
            <NavLink
              key={s.to}
              to={s.to}
              end={s.end}
              className={({ isActive }) =>
                cn(
                  'touch-target inline-flex items-center rounded-[10px] px-3 text-sm whitespace-nowrap',
                  isActive ? 'bg-surface-2 text-text font-medium' : 'text-text-2 hover:text-text',
                )
              }
            >
              {t(s.key)}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}
