import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "flex min-h-[40px] sm:min-h-[36px] w-full rounded-lg border border-borderSubtle bg-surface px-3 py-1.5 text-sm text-ink placeholder:text-slate-500 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-600/35 focus-visible:border-cobalt-600 disabled:cursor-not-allowed disabled:bg-subtle disabled:text-slate-600",
      className
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Label = React.forwardRef<
  HTMLLabelElement,
  React.LabelHTMLAttributes<HTMLLabelElement>
>(({ className, ...props }, ref) => (
  <label
    ref={ref}
    className={cn("text-xs font-medium text-slateMuted", className)}
    {...props}
  />
));
Label.displayName = "Label";

export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <select
    ref={ref}
    className={cn(
      "flex min-h-[40px] sm:min-h-[36px] w-full rounded-lg border border-borderSubtle bg-surface px-3 py-1.5 text-sm text-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-600/35 focus-visible:border-cobalt-600 disabled:cursor-not-allowed disabled:bg-subtle disabled:text-slate-600",
      className
    )}
    {...props}
  >
    {children}
  </select>
));
Select.displayName = "Select";
