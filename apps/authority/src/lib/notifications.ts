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
