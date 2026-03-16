import type { DsStatDisplayProps, DsTrendTone } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const TREND_CLASS: Record<DsTrendTone, string> = {
  gain: "text-[var(--ds-financial-gain)]",
  loss: "text-[var(--ds-financial-loss)]",
  neutral: "text-[var(--ds-financial-neutral)]",
};

const VALUE_TONE_CLASS: Record<DsTrendTone, string> = {
  gain: "ds-data-tone-gain",
  loss: "ds-data-tone-loss",
  neutral: "ds-data-tone-neutral",
};

export default function StatDisplay({
  label,
  value,
  delta,
  trend = "neutral",
  valueTone,
  className,
  ...props
}: DsStatDisplayProps) {
  const valueToneClass = valueTone != null ? VALUE_TONE_CLASS[valueTone] : null;
  return (
    <div className={cx("grid gap-1.5", className)} {...props}>
      <div className="ds-caption">{label}</div>
      <div className={cx("ds-data text-lg leading-none", valueToneClass)}>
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
