import type { DsEmptyStateProps } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

export default function EmptyState({
  heading,
  message = "No items found.",
  action,
  className,
  ...props
}: DsEmptyStateProps) {
  return (
    <div
      className={cx(
        "ds-surface grid justify-items-center gap-2 py-10 text-center",
        className,
      )}
      {...props}
    >
      <h3 className="ds-h4">{heading}</h3>
      <p className="ds-body text-[var(--ds-text-muted)]">{message}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
