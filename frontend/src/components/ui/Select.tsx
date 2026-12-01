import { type SelectHTMLAttributes, forwardRef } from "react";

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  hasError?: boolean;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  ({ hasError = false, className = "", children, ...props }, ref) => (
    <select
      ref={ref}
      className={`h-9 w-full rounded-md border bg-surface px-3 text-sm text-text-primary focus:outline-none focus:ring-2 focus:ring-brand/40 disabled:cursor-not-allowed disabled:opacity-50 ${
        hasError ? "border-status-critical focus:ring-status-critical/40" : "border-border"
      } ${className}`}
      {...props}
    >
      {children}
    </select>
  ),
);

Select.displayName = "Select";
