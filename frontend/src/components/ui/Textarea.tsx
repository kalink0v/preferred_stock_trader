import { forwardRef } from "react";
import type { TextareaHTMLAttributes } from "react";
import { cx } from "@/components/ui/types";

const BASE_TEXTAREA_CLASS =
  "w-full min-h-24 rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-primary)] placeholder:text-[var(--ds-text-muted)] transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--ds-text-accent)] focus:border-[var(--ds-border-strong)] disabled:cursor-not-allowed disabled:opacity-60";

const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => {
    return <textarea ref={ref} className={cx(BASE_TEXTAREA_CLASS, className)} {...props} />;
  },
);

Textarea.displayName = "Textarea";

export default Textarea;
