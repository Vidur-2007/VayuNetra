// Left nav: six items, icon + word (C0.6). Same body renders in the mobile sheet.
import { NavLink, useLocation, useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { LogOut } from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { cn } from '@/lib/utils';
import { Logo } from './Logo';
import { NAV } from './nav';
import { LanguageSwitch } from './LanguageSwitch';

export function SidebarBody({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const signOut = useAuth((s) => s.signOut);
  return (
    <div className="flex h-full min-h-0 flex-col gap-6 p-3">
      <div className="px-2 pt-1">
        <Logo />
      </div>
      <nav aria-label={t('nav.main')} className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto">
        {NAV.map((item) => {
          const Icon = item.icon;
          const extra = item.match?.some((m) => pathname.startsWith(m)) ?? false;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              data-testid={`nav-${item.labelKey.split('.')[1]}`}
              className={({ isActive }) =>
                cn(
                  'flex min-h-11 items-center gap-3 rounded-[10px] px-3 text-[14px] transition-colors duration-150 md:min-h-10',
                  isActive || extra ? 'bg-surface-2 text-text font-medium' : 'text-text-2 hover:bg-surface-2/60 hover:text-text',
                )
              }
            >
              <Icon className="size-[18px] shrink-0" aria-hidden />
              <span className="truncate">{t(item.labelKey)}</span>
            </NavLink>
          );
        })}
      </nav>
      <LanguageSwitch />
      <button
        type="button"
        onClick={() => {
          signOut();
          navigate('/sign-in');
        }}
        className="text-text-2 hover:bg-surface-2 hover:text-text flex min-h-11 items-center gap-3 rounded-[10px] px-3 text-[14px] md:min-h-10"
      >
        <LogOut className="size-[18px]" aria-hidden />
        {t('shell.sign_out')}
      </button>
    </div>
  );
}
