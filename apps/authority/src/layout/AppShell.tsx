// Authority shell (C0.6): left nav, top bar, Ctrl/⌘K palette, live feeds, mock badge.
import { lazy, Suspense, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AnimatedOutlet } from '@/app/AnimatedOutlet';
import { LoadingState, StaleBanner } from '@/components/StateViews';
import { useStreamStatus } from '@/lib/live/useEventStream';
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet';
const CommandPalette = lazy(() => import('./CommandPalette').then((m) => ({ default: m.CommandPalette })));
import { LiveFeeds } from './LiveFeeds';
import { MockBadge } from './MockBadge';
import { SidebarBody } from './Sidebar';
import { TopBar } from './TopBar';

export function AppShell() {
  const { t } = useTranslation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  // Load the palette chunk on first use only.
  const [paletteUsed, setPaletteUsed] = useState(false);
  useEffect(() => {
    if (paletteOpen) setPaletteUsed(true);
  }, [paletteOpen]);
  const offline = useStreamStatus((s) => s.byPath['/stream'] === 'offline' || s.byPath['/intel/stream'] === 'offline');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <div className="flex h-dvh overflow-hidden">
      <a href="#main" className="bg-accent text-on-accent sr-only z-50 rounded-[10px] px-3 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2">
        {t('shell.skip')}
      </a>
      <aside className="bg-surface hidden w-56 shrink-0 md:block" data-testid="sidebar">
        <SidebarBody />
      </aside>
      <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
        <SheetContent side="left">
          <SheetTitle className="sr-only">{t('shell.open_menu')}</SheetTitle>
          <SheetDescription className="sr-only">{t('nav.main')}</SheetDescription>
          <SidebarBody onNavigate={() => setMenuOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onSearch={() => setPaletteOpen(true)} onMenu={() => setMenuOpen(true)} />
        {offline && (
          <StaleBanner className="mx-2 mt-2 md:mx-4">Live updates paused: the server stream dropped. Screens show the last data received and reconnect on their own.</StaleBanner>
        )}
        <main id="main" className="min-h-0 flex-1 overflow-y-auto">
          <Suspense fallback={<LoadingState className="p-6" />}>
            <AnimatedOutlet />
          </Suspense>
        </main>
      </div>
      {paletteUsed && (
        <Suspense fallback={null}>
          <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
        </Suspense>
      )}
      <LiveFeeds />
      <MockBadge />
    </div>
  );
}
