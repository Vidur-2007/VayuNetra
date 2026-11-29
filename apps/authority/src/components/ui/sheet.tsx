// Sheet / drawer — adapted from shadcn/ui (Radix Dialog). Used for the right drawer and the mobile nav.
import * as React from 'react';
import { Dialog as D } from 'radix-ui';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';

export const Sheet = D.Root;
export const SheetTitle = D.Title;
export const SheetDescription = D.Description;

const SIDE = {
  right: 'inset-y-0 right-0 h-full w-[min(420px,100%)]',
  left: 'inset-y-0 left-0 h-full w-[min(300px,85%)]',
  bottom: 'inset-x-0 bottom-0 max-h-[85dvh] rounded-t-[18px]',
} as const;

export function SheetContent({
  side = 'right',
  className,
  children,
  ...props
}: React.ComponentProps<typeof D.Content> & { side?: keyof typeof SIDE }) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-black/50" />
      <D.Content className={cn('bg-surface text-text fixed z-50 flex flex-col overflow-y-auto outline-none', SIDE[side], className)} {...props}>
        {children}
        <D.Close className="text-text-2 hover:text-text absolute top-2 right-2 grid size-11 place-items-center rounded-[10px]">
          <X className="size-4" aria-hidden />
          <span className="sr-only">Close</span>
        </D.Close>
      </D.Content>
    </D.Portal>
  );
}
