import { forwardRef } from "react";
import type { SelectHTMLAttributes } from "react";
import { cx } from "@/components/ui/types";

const BASE_SELECT_CLASS =
  "w-full rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-primary)] transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--ds-text-accent)] focus:border-[var(--ds-border-strong)] disabled:cursor-not-allowed disabled:opacity-60";

const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...props }, ref) => {
    return <select ref={ref} className={cx(BASE_SELECT_CLASS, className)} {...props} />;
  },
);

Select.displayName = "Select";

export default Select;
