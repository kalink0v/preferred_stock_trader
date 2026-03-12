import type { DsCardProps, DsCardVariant } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const CARD_VARIANT_CLASS: Record<DsCardVariant, string> = {
  default: "ds-surface",
  elevated: "ds-surface-elevated",
  interactive:
    "ds-surface cursor-pointer transition-colors hover:border-[var(--ds-border-strong)] hover:bg-[var(--ds-bg-card-elevated)]",
};

export default function Card({
  variant = "default",
  header,
  footer,
  className,
  children,
  ...props
}: DsCardProps) {
  return (
    <section className={cx(CARD_VARIANT_CLASS[variant], className)} {...props}>
      {header ? (
        <header className="mb-4 border-b border-[var(--ds-border-muted)] pb-3">
          {header}
        </header>
      ) : null}
      {children}
      {footer ? (
        <footer className="mt-4 border-t border-[var(--ds-border-muted)] pt-3">
          {footer}
        </footer>
      ) : null}
    </section>
  );
}
