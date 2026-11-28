import { ClipboardList, Map, Network, ShieldCheck, SlidersHorizontal, TrendingUp, type LucideIcon } from 'lucide-react';

export interface NavItem {
  to: string;
  labelKey: string;
  icon: LucideIcon;
  end?: boolean;
  /** Extra path prefixes that count as active (e.g. /incident/:id for Command Center). */
  match?: string[];
}

/** Six screens (laptop 2 spec), icon + word. */
export const NAV: NavItem[] = [
  { to: '/', labelKey: 'nav.map', icon: Map, end: true },
  { to: '/incident', labelKey: 'nav.command', icon: Network, match: ['/incident/'] },
  { to: '/forecast', labelKey: 'nav.forecast', icon: TrendingUp },
  { to: '/mitigation', labelKey: 'nav.mitigation', icon: SlidersHorizontal },
  { to: '/incidents', labelKey: 'nav.incidents', icon: ClipboardList },
  { to: '/trust', labelKey: 'nav.trust', icon: ShieldCheck },
];
