import type { DsBadgeProps, DsBadgeVariant } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const BADGE_VARIANT_CLASS: Record<DsBadgeVariant, string> = {
  status:
    "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-status-info)] border border-[var(--ds-status-info)]",
  category:
    "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] border border-[var(--ds-border-muted)]",
  ticker:
    "bg-[var(--ds-bg-card)] text-[var(--ds-text-primary)] border border-[var(--ds-border-strong)] font-semibold",
  gain:
    "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-financial-gain)] border border-[var(--ds-financial-gain)]",
  loss:
    "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-financial-loss)] border border-[var(--ds-financial-loss)]",
  neutral:
    "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-financial-neutral)] border border-[var(--ds-financial-neutral)]",
};

export default function Badge({
  variant = "status",
  className,
  children,
  ...props
}: DsBadgeProps) {
  return (
    <span
      className={cx(
        "inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium",
        BADGE_VARIANT_CLASS[variant],
        className,
      )}
      {...props}
    >
      {children}
    </span>
  );
}
