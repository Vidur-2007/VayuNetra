// 280ms fade + 8px rise page transition; crossfade only under reduced motion (master §12.7).
import type { ReactNode } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { pageTransition, pageTransitionReduced } from '@/design/motion';

export function PageTransition({ children }: { children: ReactNode }) {
  const reduced = useReducedMotion();
  return (
    <motion.div initial="initial" animate="animate" exit="exit" variants={reduced ? pageTransitionReduced : pageTransition}>
      {children}
    </motion.div>
  );
}
