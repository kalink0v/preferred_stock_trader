import type { DsPageHeaderProps } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

export default function PageHeader({
  title,
  subtitle,
  actions,
  className,
  ...props
}: DsPageHeaderProps) {
  return (
    <header className={cx("mb-6 flex items-start justify-between gap-4", className)} {...props}>
      <div className="min-w-0 space-y-1">
        <h1 className="text-2xl font-bold text-[var(--ds-text-primary)]">{title}</h1>
        {subtitle ? <p className="text-sm text-[var(--ds-text-muted)]">{subtitle}</p> : null}
      </div>
      {actions ? <div className="shrink-0">{actions}</div> : null}
    </header>
  );
}
