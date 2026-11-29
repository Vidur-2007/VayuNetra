// Dialog — adapted from shadcn/ui (Radix). Ink: no shadow; surface step + 10 px radius.
import * as React from 'react';
import { Dialog as D } from 'radix-ui';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';

export const Dialog = D.Root;
export const DialogTrigger = D.Trigger;
export const DialogClose = D.Close;

export function DialogContent({
  className,
  children,
  showClose = true,
  ...props
}: React.ComponentProps<typeof D.Content> & { showClose?: boolean }) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-black/60" />
      <D.Content
        className={cn(
          'bg-surface text-text fixed top-1/2 left-1/2 z-50 grid w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 gap-4 rounded-[18px] p-6 outline-none',
          className,
        )}
        {...props}
      >
        {children}
        {showClose && (
          <D.Close className="text-text-2 hover:text-text absolute top-3 right-3 grid size-11 place-items-center rounded-[10px] md:size-9">
            <X className="size-4" aria-hidden />
            <span className="sr-only">Close</span>
          </D.Close>
        )}
      </D.Content>
    </D.Portal>
  );
}

export function DialogTitle({ className, ...props }: React.ComponentProps<typeof D.Title>) {
  return <D.Title className={cn('font-display text-[20px] leading-7 font-semibold', className)} {...props} />;
}
export function DialogDescription({ className, ...props }: React.ComponentProps<typeof D.Description>) {
  return <D.Description className={cn('text-text-2 text-[13px] leading-5', className)} {...props} />;
}
