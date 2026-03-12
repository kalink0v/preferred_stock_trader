import type { DsFormFieldProps } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

export default function FormField({
  label,
  helpText,
  error,
  required = false,
  className,
  children,
  ...props
}: DsFormFieldProps) {
  const describedById = props.id ? `${props.id}-help` : undefined;
  const errorId = props.id ? `${props.id}-error` : undefined;

  return (
    <div className={cx("grid gap-1.5", className)} {...props}>
      {label ? (
        <label className="ds-caption text-[var(--ds-text-secondary)]" htmlFor={props.id}>
          {label}
          {required ? <span className="ml-1 text-[var(--ds-status-error)]">*</span> : null}
        </label>
      ) : null}
      {children}
      {helpText ? (
        <p id={describedById} className="ds-caption text-[var(--ds-text-muted)]">
          {helpText}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="ds-caption text-[var(--ds-status-error)]">
          {error}
        </p>
      ) : null}
    </div>
  );
}
