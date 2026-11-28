// Top bar (C0.6): ward search (top-left, Jakob's law), replay indicator, live dot, notifications. Contour texture strip.
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { Popover } from 'radix-ui';
import { Bell, Menu, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useReplayState } from '@/lib/api/hooks';
import { useStreamStatus, type StreamStatus } from '@/lib/live/useEventStream';
import { useNotes } from '@/lib/notifications';
import { ageLabel, fmtDateTime, humanize } from '@/lib/format';
import { cn } from '@/lib/utils';

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);

function LiveDot() {
  const { t } = useTranslation();
  const byPath = useStreamStatus((s) => s.byPath);
  const all = Object.values(byPath);
  const status: StreamStatus = !all.length
    ? 'connecting'
    : all.includes('offline')
      ? 'offline'
      : all.includes('connecting')
        ? 'connecting'
        : all.includes('mock')
          ? 'mock'
          : 'live';
  const label = t(`shell.${status}`);
  return (
    <span data-testid="live-dot" data-status={status} className="text-text-2 inline-flex items-center gap-2 text-[13px] whitespace-nowrap" title={label}>
      <span aria-hidden className={cn('size-2 rounded-full', status === 'live' || status === 'mock' ? 'bg-text' : 'border-text-2 border', status === 'offline' && 'bg-transparent')} />
      <span className="hidden sm:inline">{label}</span>
    </span>
  );
}

function ReplayIndicator() {
  const { t } = useTranslation();
  const { data } = useReplayState();
  if (!data?.active) return null;
  return (
    <span data-testid="replay-indicator" className="bg-surface-2 text-text inline-flex h-8 items-center gap-1.5 rounded-[6px] px-2.5 text-[13px] whitespace-nowrap">
      <span aria-hidden>⟲</span>
      <span>{t('shell.replay')}</span>
      <span className="text-text-2 hidden md:inline">· {humanize(data.episode_id ?? '')}</span>
      {data.clock && <span className="tabular text-text-2 hidden lg:inline">· {fmtDateTime(data.clock)} IST</span>}
    </span>
  );
}

function Notifications() {
  const { t } = useTranslation();
  const { items, markAllRead } = useNotes();
  const unread = items.filter((n) => !n.read).length;
  return (
    <Popover.Root onOpenChange={(o) => !o && markAllRead()}>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon" aria-label={`${t('shell.notifications')}${unread ? ` (${unread} new)` : ''}`} className="relative" data-testid="notifications">
          <Bell className="size-[18px]" aria-hidden />
          {unread > 0 && <span className="bg-text text-bg tabular absolute top-1 right-1 grid min-w-4 place-items-center rounded-full px-1 text-[10px] leading-4">{unread}</span>}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} className="bg-surface-2 text-text z-50 w-[min(22rem,calc(100vw-1rem))] rounded-[10px] p-2 outline-none">
          <p className="px-2 py-1.5 text-[13px] font-medium">{t('shell.notifications')}</p>
          {items.length === 0 ? (
            <p className="text-text-2 px-2 py-4 text-[13px]">{t('shell.no_notifications')}</p>
          ) : (
            <ul className="max-h-80 overflow-y-auto">
              {items.map((n) => {
                const body = (
                  <>
                    <span className="flex items-baseline justify-between gap-2">
                      <span className={cn('text-[14px]', !n.read && 'font-medium')}>{n.title}</span>
                      <span className="text-text-2 shrink-0 text-[12px]">{ageLabel(n.at)}</span>
                    </span>
                    {n.body && <span className="text-text-2 line-clamp-2 text-[13px] leading-5">{n.body}</span>}
                  </>
                );
                return (
                  <li key={n.id}>
                    {n.href ? (
                      <Popover.Close asChild>
                        <Link to={n.href} className="hover:bg-line block rounded-[6px] px-2 py-2">
                          {body}
                        </Link>
                      </Popover.Close>
                    ) : (
                      <div className="px-2 py-2">{body}</div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

export function TopBar({ onSearch, onMenu }: { onSearch: () => void; onMenu: () => void }) {
  const { t } = useTranslation();
  return (
    <header className="bg-surface bg-contours flex h-14 shrink-0 items-center gap-2 px-2 md:px-4">
      <Button variant="ghost" size="icon" className="md:hidden" onClick={onMenu} aria-label={t('shell.open_menu')}>
        <Menu className="size-5" aria-hidden />
      </Button>
      <button
        type="button"
        onClick={onSearch}
        data-testid="search-trigger"
        className="bg-surface-2 text-text-2 hover:text-text flex h-11 min-w-0 flex-1 items-center gap-2 rounded-[6px] px-3 text-[14px] md:h-9 md:max-w-sm"
      >
        <Search className="size-4 shrink-0" aria-hidden />
        <span className="truncate">
          <span className="hidden sm:inline">{t('shell.search')}</span>
          <span className="sm:hidden">{t('shell.search_short')}</span>
        </span>
        <kbd className="tabular border-line ml-auto hidden rounded-[4px] border px-1.5 text-[12px] whitespace-nowrap lg:inline">{isMac ? '⌘' : 'Ctrl'} K</kbd>
      </button>
      <div className="ml-auto flex items-center gap-2 md:gap-3">
        <ReplayIndicator />
        <LiveDot />
        <Notifications />
      </div>
    </header>
  );
}
