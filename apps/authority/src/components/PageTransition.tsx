// Page transition — §12.7: 280 ms fade + 8 px rise. Reduced motion handled by MotionConfig in providers.
import type { ReactNode } from 'react';
import { motion } from 'motion/react';
import { pageTransition } from '@/lib/motion';
import { cn } from '@/lib/utils';

export function PageTransition({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.div variants={pageTransition} initial="initial" animate="animate" exit="exit" className={cn('min-h-0', className)}>
      {children}
    </motion.div>
  );
}

/** Standard page header: one H1 and a one-line plain description (§12: each screen says what it does). */
export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3 pb-4">
      <div className="min-w-0">
        <h1 className="font-display text-[28px] leading-[34px] font-semibold">{title}</h1>
        {description && <p className="text-text-2 mt-1 max-w-prose text-[15px] leading-6">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  );
}
