// Demo sign-in (no real auth): one "Enter as authority" button. Persists for the browser session.
import { create } from 'zustand';

const KEY = 'vn.authority.session';
const read = () => {
  try {
    return sessionStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
};

interface AuthState {
  signedIn: boolean;
  signIn: () => void;
  signOut: () => void;
}

export const useAuth = create<AuthState>((set) => ({
  signedIn: read(),
  signIn: () => {
    try {
      sessionStorage.setItem(KEY, '1');
    } catch {
      /* private mode: session-only */
    }
    set({ signedIn: true });
  },
  signOut: () => {
    try {
      sessionStorage.removeItem(KEY);
    } catch {
      /* ignore */
    }
    set({ signedIn: false });
  },
}));
