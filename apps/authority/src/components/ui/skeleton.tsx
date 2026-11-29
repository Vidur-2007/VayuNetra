import { cn } from '@/lib/utils';

/** Static skeleton block (no shimmer loop: §12.7 forbids looping decoration). */
export function Skeleton({ className, ...props }: React.ComponentProps<'div'>) {
  return <div aria-hidden className={cn('bg-surface-2 rounded-[10px]', className)} {...props} />;
}
