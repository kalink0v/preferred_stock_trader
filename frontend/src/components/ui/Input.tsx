import { forwardRef } from "react";
import type { InputHTMLAttributes } from "react";
import { cx } from "@/components/ui/types";

const BASE_INPUT_CLASS =
  "w-full rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-primary)] placeholder:text-[var(--ds-text-muted)] transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--ds-text-accent)] focus:border-[var(--ds-border-strong)] disabled:cursor-not-allowed disabled:opacity-60";

const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => {
    return <input ref={ref} className={cx(BASE_INPUT_CLASS, className)} {...props} />;
  },
);

Input.displayName = "Input";

export default Input;
