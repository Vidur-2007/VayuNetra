import * as React from 'react';
import { cn } from '@/lib/utils';

// Master §12.6: no borders by default; separate with surface steps and space. Cards use radius 10.
function Card({ className, ...props }: React.ComponentProps<'div'>) {
  return <div data-slot="card" className={cn('bg-surface text-text flex flex-col gap-4 rounded-[10px] p-6', className)} {...props} />;
}
function CardHeader({ className, ...props }: React.ComponentProps<'div'>) {
  return <div data-slot="card-header" className={cn('flex flex-col gap-1', className)} {...props} />;
}
// `as`: the page's own heading nesting decides the level (h2 when the card is a page's own
// top-level section, e.g. Alerts' list; h3 when a card nests under a page's h2, e.g. Landing's
// portal cards under a "What/Where/.../Do" section) — never guess and risk skipping a level.
function CardTitle({ className, as: Comp = 'h3', ...props }: React.ComponentProps<'h3'> & { as?: 'h2' | 'h3' }) {
  return <Comp data-slot="card-title" className={cn('font-display text-base font-semibold', className)} {...props} />;
}
function CardDescription({ className, ...props }: React.ComponentProps<'p'>) {
  return <p data-slot="card-description" className={cn('text-text-2 text-sm', className)} {...props} />;
}
function CardContent({ className, ...props }: React.ComponentProps<'div'>) {
  return <div data-slot="card-content" className={cn(className)} {...props} />;
}

export { Card, CardHeader, CardTitle, CardDescription, CardContent };
