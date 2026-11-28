// Motion presets — master §12.7: 120–240 ms ease-out; page transitions 280 ms fade + 8 px rise. No bounce, no loops.
import type { Transition, Variants } from 'motion/react';

export const ease = [0.22, 1, 0.36, 1] as const;
export const dur = { fast: 0.12, base: 0.18, slow: 0.24, page: 0.28 } as const;

export const pageTransition: Variants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: dur.page, ease } },
  exit: { opacity: 0, transition: { duration: dur.fast, ease } },
};

export const fadeIn: Variants = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: dur.base, ease } },
};

/** Agent-step reveal (§12.7: appears only when its SSE event arrives). */
export const stepReveal: Variants = {
  initial: { opacity: 0, y: 4 },
  animate: { opacity: 1, y: 0, transition: { duration: dur.slow, ease } },
};

export const drawer: Transition = { duration: dur.slow, ease };
