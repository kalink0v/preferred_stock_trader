import type {
  DsButtonProps,
  DsButtonSize,
  DsButtonVariant,
} from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const BUTTON_VARIANT_CLASS: Record<DsButtonVariant, string> = {
  primary:
    "bg-[var(--ds-text-accent)] text-[var(--ds-bg-card)] border border-transparent hover:brightness-110 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ds-text-accent)]",
  secondary:
    "bg-[var(--ds-bg-card)] text-[var(--ds-text-primary)] border border-[var(--ds-border-default)] hover:border-[var(--ds-border-strong)] hover:bg-[var(--ds-bg-card-elevated)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ds-border-strong)]",
  danger:
    "bg-[var(--ds-status-error)] text-[var(--ds-bg-card)] border border-transparent hover:brightness-110 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ds-status-error)]",
  ghost:
    "bg-transparent text-[var(--ds-text-secondary)] border border-transparent hover:text-[var(--ds-text-primary)] hover:bg-[var(--ds-bg-card-elevated)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ds-border-strong)]",
};

const BUTTON_SIZE_CLASS: Record<DsButtonSize, string> = {
  sm: "h-8 px-3 text-sm",
  md: "h-10 px-4 text-sm",
  lg: "h-12 px-5 text-base",
};

export default function Button({
  variant = "primary",
  size = "md",
  loading = false,
  loadingLabel = "Loading...",
  disabled,
  className,
  children,
  ...props
}: DsButtonProps) {
  const isDisabled = Boolean(disabled || loading);

  return (
    <button
      type="button"
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60",
        BUTTON_VARIANT_CLASS[variant],
        BUTTON_SIZE_CLASS[size],
        className,
      )}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? (
        <>
          <span
            className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"
            aria-hidden="true"
          />
          <span>{loadingLabel}</span>
        </>
      ) : (
        children
      )}
    </button>
  );
}
