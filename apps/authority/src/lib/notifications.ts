// Notification list for the top-bar bell, fed by the data and intel streams.
import { create } from 'zustand';

export interface Note {
  id: string;
  title: string;
  body?: string;
  at: string;
  href?: string;
  read: boolean;
}

interface NotesState {
  items: Note[];
  push: (n: Omit<Note, 'read'>) => void;
  markAllRead: () => void;
}

export const useNotes = create<NotesState>((set) => ({
  items: [],
  push: (n) => set((s) => (s.items.some((x) => x.id === n.id) ? s : { items: [{ ...n, read: false }, ...s.items].slice(0, 30) })),
  markAllRead: () => set((s) => ({ items: s.items.map((n) => ({ ...n, read: true })) })),
}));

/** One-time map pulse for a newly opened incident (C2). The map consumes it once and clears it. */
export interface Pulse {
  id: string;
  lat: number;
  lng: number;
}
interface PulseState {
  pulse: Pulse | null;
  fire: (p: Pulse) => void;
  clear: () => void;
}
export const usePulse = create<PulseState>((set) => ({
  pulse: null,
  fire: (pulse) => set({ pulse }),
  clear: () => set({ pulse: null }),
}));
