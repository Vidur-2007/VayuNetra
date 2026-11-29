// Command list — adapted from shadcn/ui (cmdk), restyled to master §12.
import * as React from 'react';
import { Command as C } from 'cmdk';
import { Search } from 'lucide-react';
import { cn } from '@/lib/utils';

export function Command({ className, ...props }: React.ComponentProps<typeof C>) {
  return <C className={cn('text-text flex h-full w-full flex-col overflow-hidden', className)} {...props} />;
}

export function CommandInput({ className, ...props }: React.ComponentProps<typeof C.Input>) {
  return (
    <div className="border-line flex items-center gap-2 border-b px-4">
      <Search className="text-text-2 size-4 shrink-0" aria-hidden />
      <C.Input className={cn('placeholder:text-text-2 h-12 w-full bg-transparent text-[15px] outline-none', className)} {...props} />
    </div>
  );
}

export function CommandList({ className, ...props }: React.ComponentProps<typeof C.List>) {
  return <C.List className={cn('max-h-[min(24rem,60dvh)] overflow-y-auto p-2', className)} {...props} />;
}
export function CommandEmpty(props: React.ComponentProps<typeof C.Empty>) {
  return <C.Empty className="text-text-2 py-6 text-center text-[13px]" {...props} />;
}
export function CommandGroup({ className, ...props }: React.ComponentProps<typeof C.Group>) {
  return (
    <C.Group
      className={cn('[&_[cmdk-group-heading]]:text-text-2 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[13px]', className)}
      {...props}
    />
  );
}
export function CommandItem({ className, ...props }: React.ComponentProps<typeof C.Item>) {
  return (
    <C.Item
      className={cn(
        'data-[selected=true]:bg-surface-2 flex min-h-11 cursor-pointer items-center gap-3 rounded-[10px] px-2 text-[14px] outline-none select-none md:min-h-9 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-text-2',
        className,
      )}
      {...props}
    />
  );
}
