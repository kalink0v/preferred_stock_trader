import type { DsSkeletonProps } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

function SkeletonBase({ className, ...props }: DsSkeletonProps) {
  return (
    <div
      className={cx(
        "animate-pulse rounded-md bg-[var(--ds-bg-card-elevated)] border border-[var(--ds-border-muted)]",
        className,
      )}
      aria-hidden="true"
      {...props}
    />
  );
}

function CardSkeleton() {
  return (
    <div className="ds-surface space-y-3">
      <SkeletonBase className="h-5 w-1/3" />
      <SkeletonBase className="h-4 w-full" />
      <SkeletonBase className="h-4 w-5/6" />
      <SkeletonBase className="h-24 w-full" />
    </div>
  );
}

function TableRowSkeleton({ columns = 4 }: { columns?: number }) {
  return (
    <div className="grid grid-cols-4 gap-2">
      {Array.from({ length: columns }).map((_, idx) => (
        <SkeletonBase key={idx} className="h-6 w-full" />
      ))}
    </div>
  );
}

function StatSkeleton() {
  return (
    <div className="grid gap-2">
      <SkeletonBase className="h-3 w-20" />
      <SkeletonBase className="h-7 w-28" />
      <SkeletonBase className="h-3 w-16" />
    </div>
  );
}

const Skeleton = Object.assign(SkeletonBase, {
  Card: CardSkeleton,
  TableRow: TableRowSkeleton,
  Stat: StatSkeleton,
});

export default Skeleton;
