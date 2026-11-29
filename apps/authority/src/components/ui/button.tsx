// Button — adapted from shadcn/ui, restyled to the main theme (neem pill, no bounce, no glow, ≥ 44 px touch target on touch).
import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { Slot } from 'radix-ui';
import { cn } from '@/lib/utils';

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-full text-[14px] font-semibold whitespace-nowrap transition-colors duration-150 ease-out outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        primary: 'bg-accent text-on-accent hover:bg-[var(--accent-d)]',
        secondary: 'bg-surface-2 text-text hover:bg-line',
        ghost: 'text-text-2 hover:bg-surface-2 hover:text-text',
        outline: 'border border-line text-text hover:bg-surface-2',
        link: 'text-accent underline-offset-4 hover:underline',
      },
      size: {
        md: 'h-11 px-4 md:h-9',
        sm: 'h-10 px-3 md:h-8',
        lg: 'h-12 px-6 text-[15px]',
        icon: 'size-11 md:size-9',
      },
    },
    defaultVariants: { variant: 'secondary', size: 'md' },
  },
);

export interface ButtonProps extends React.ComponentProps<'button'>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export function Button({ className, variant, size, asChild = false, type, ...props }: ButtonProps) {
  const Comp = asChild ? Slot.Root : 'button';
  return <Comp type={asChild ? undefined : (type ?? 'button')} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}

export { buttonVariants };
