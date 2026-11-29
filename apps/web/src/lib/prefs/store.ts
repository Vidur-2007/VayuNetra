// Onboarding/citizen preferences — persisted to localStorage with try/catch (D1 done-when).
import { create } from 'zustand';
import type { Lang } from '@/contract/types';

const KEY = 'vn.prefs';

export interface Prefs {
  ward_id: string | null;
  lang: Lang;
  alerts_opt_in: boolean;
  onboarded: boolean;
}

const defaults: Prefs = { ward_id: null, lang: 'en', alerts_opt_in: false, onboarded: false };

function read(): Prefs {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? { ...defaults, ...(JSON.parse(raw) as Partial<Prefs>) } : defaults;
  } catch {
    return defaults;
  }
}

function write(p: Prefs) {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    /* storage blocked: preferences stay session-only */
  }
}

interface PrefsState extends Prefs {
  set: (patch: Partial<Prefs>) => void;
}

export const usePrefs = create<PrefsState>((set, get) => ({
  ...read(),
  set: (patch) => {
    const next = { ...get(), ...patch };
    write(next);
    set(patch);
  },
}));
