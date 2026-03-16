import type { DsPageShellProps, DsPageShellVariant } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const PAGE_SHELL_VARIANT_CLASS: Record<DsPageShellVariant, string> = {
  dashboard: "mx-auto max-w-[1400px] px-[var(--ds-page-px)] py-[var(--ds-page-py)]",
  detail: "mx-auto max-w-7xl px-[var(--ds-page-px)] py-[var(--ds-page-py)]",
  tool: "mx-auto max-w-7xl px-[var(--ds-page-px)] py-[var(--ds-page-py)]",
  form: "flex min-h-[calc(100vh-8rem)] items-center justify-center px-6 py-12",
  "full-width": "px-[var(--ds-page-px)] py-[var(--ds-page-py)]",
};

export default function PageShell({
  variant = "detail",
  className,
  children,
  ...props
}: DsPageShellProps) {
  return (
    <main className={cx(PAGE_SHELL_VARIANT_CLASS[variant], className)} {...props}>
      {children}
    </main>
  );
}
