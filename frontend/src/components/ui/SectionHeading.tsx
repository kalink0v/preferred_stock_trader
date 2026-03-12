import type { DsSectionHeadingProps } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

export default function SectionHeading({
  heading,
  subtitle,
  action,
  className,
  ...props
}: DsSectionHeadingProps) {
  return (
    <div
      className={cx(
        "flex items-start justify-between gap-3 border-b border-[var(--ds-border-muted)] pb-3",
        className,
      )}
      {...props}
    >
      <div className="min-w-0 space-y-1">
        <h2 className="ds-h3 text-[var(--ds-text-primary)]">{heading}</h2>
        {subtitle ? (
          <p className="ds-caption text-[var(--ds-text-muted)]">{subtitle}</p>
        ) : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}
