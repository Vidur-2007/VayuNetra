// Motion presets — master §12.7. Only animate transform, opacity and filter. 120-240ms ease-out;
// page transitions 280ms fade + 8px rise. No bounce, no looping decoration, no glow, no parallax (authority only).
import type { Transition, Variants } from 'motion/react';

export const easeOutExpo = [0.16, 1, 0.3, 1] as const;
export const spring = { type: 'spring', stiffness: 380, damping: 32 } as const satisfies Transition;

export const pageTransition: Variants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.28, ease: easeOutExpo } },
  exit: { opacity: 0, y: -6, transition: { duration: 0.18, ease: easeOutExpo } },
};

export const pageTransitionReduced: Variants = {
  initial: { opacity: 0 },
  animate: { opacity: 1, transition: { duration: 0.12 } },
  exit: { opacity: 0, transition: { duration: 0.08 } },
};

export const fadeUp: Variants = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.24, ease: easeOutExpo } },
};

export const reveal = {
  initial: 'initial',
  whileInView: 'animate',
  viewport: { once: true, amount: 0.25 },
  variants: fadeUp,
} as const;

/** `reveal`, with an extra stagger delay — for siblings revealed in the same viewport (e.g. portal cards). */
export function revealDelayed(delay: number) {
  return {
    initial: 'initial',
    whileInView: 'animate',
    viewport: { once: true, amount: 0.25 },
    variants: {
      initial: fadeUp.initial,
      animate: { ...fadeUp.animate, transition: { duration: 0.24, ease: easeOutExpo, delay } },
    } satisfies Variants,
  } as const;
}

export const pressable = { whileTap: { scale: 0.96 }, transition: spring } as const;
