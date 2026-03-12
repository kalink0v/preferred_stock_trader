import type { DsStatDisplayProps, DsTrendTone } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const TREND_CLASS: Record<DsTrendTone, string> = {
  gain: "text-[var(--ds-financial-gain)]",
  loss: "text-[var(--ds-financial-loss)]",
  neutral: "text-[var(--ds-financial-neutral)]",
};

export default function StatDisplay({
  label,
  value,
  delta,
  trend = "neutral",
  className,
  ...props
}: DsStatDisplayProps) {
  return (
    <div className={cx("grid gap-1.5", className)} {...props}>
      <div className="ds-caption">{label}</div>
      <div className="ds-data text-lg leading-none text-[var(--ds-text-primary)]">
        {value}
      </div>
      {delta ? (
        <div className={cx("ds-caption font-semibold", TREND_CLASS[trend])}>
          {delta}
        </div>
      ) : null}
    </div>
  );
}
