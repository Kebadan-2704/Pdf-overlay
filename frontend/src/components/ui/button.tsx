import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-600 focus-visible:ring-offset-1 disabled:pointer-events-none",
  {
    variants: {
      variant: {
        default:
          "bg-cobalt-600 text-white shadow-sm hover:bg-cobalt-700 active:scale-[0.99] disabled:bg-slate-300 disabled:text-slate-700 disabled:shadow-none",
        secondary:
          "bg-subtle text-ink border border-borderSubtle hover:bg-slate-200/70 disabled:bg-slate-100 disabled:text-slate-600",
        outline:
          "border border-borderSubtle bg-surface text-ink hover:bg-subtle disabled:bg-slate-50 disabled:text-slate-600",
        ghost:
          "text-slateMuted hover:bg-subtle hover:text-ink disabled:text-slate-500",
        destructive:
          "bg-red-600 text-white hover:bg-red-700 disabled:bg-red-200 disabled:text-red-900",
      },
      size: {
        default: "min-h-[40px] px-4 py-2",
        sm: "min-h-[36px] rounded-md px-3 text-xs",
        lg: "min-h-[44px] rounded-lg px-5",
        icon: "h-10 w-10 sm:h-9 sm:w-9",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
);
Button.displayName = "Button";
