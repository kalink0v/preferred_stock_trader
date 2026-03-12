import type {
  HTMLAttributes,
  TdHTMLAttributes,
  ThHTMLAttributes,
} from "react";
import type { DsTableDensity, DsTableProps } from "@/components/ui/types";
import { cx } from "@/components/ui/types";

const DENSITY_CLASS: Record<DsTableDensity, string> = {
  compact: "text-xs [&_th]:px-2 [&_th]:py-1.5 [&_td]:px-2 [&_td]:py-1.5",
  default: "text-sm [&_th]:px-3 [&_th]:py-2 [&_td]:px-3 [&_td]:py-2",
};

function TableRoot({
  density = "default",
  striped = false,
  hoverable = false,
  className,
  children,
  ...props
}: DsTableProps) {
  return (
    <div
      className={cx(
        "w-full overflow-x-auto rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]",
        DENSITY_CLASS[density],
        striped && "[&_tbody_tr:nth-child(even)]:bg-[var(--ds-bg-card-elevated)]",
        hoverable && "[&_tbody_tr:hover]:bg-[var(--ds-bg-card-elevated)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

function TableElement({
  className,
  children,
  ...props
}: HTMLAttributes<HTMLTableElement>) {
  return (
    <table className={cx("min-w-full border-collapse", className)} {...props}>
      {children}
    </table>
  );
}

function TableHead({ className, children, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
  return (
    <thead
      className={cx(
        "border-b border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]",
        className,
      )}
      {...props}
    >
      {children}
    </thead>
  );
}

function TableBody({ className, children, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
  return (
    <tbody className={cx("text-[var(--ds-text-secondary)]", className)} {...props}>
      {children}
    </tbody>
  );
}

function TableRow({ className, children, ...props }: HTMLAttributes<HTMLTableRowElement>) {
  return (
    <tr className={cx("border-b border-[var(--ds-border-muted)] last:border-b-0", className)} {...props}>
      {children}
    </tr>
  );
}

function TableHeaderCell({
  className,
  children,
  ...props
}: ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cx(
        "text-left font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]",
        className,
      )}
      {...props}
    >
      {children}
    </th>
  );
}

function TableCell({
  className,
  children,
  ...props
}: TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td className={cx("text-[var(--ds-text-secondary)]", className)} {...props}>
      {children}
    </td>
  );
}

function TableEmptyRow({
  message = "No data available.",
  colSpan = 1,
  className,
}: {
  message?: string;
  colSpan?: number;
  className?: string;
}) {
  return (
    <TableRow>
      <TableCell
        colSpan={colSpan}
        className={cx("py-6 text-center text-[var(--ds-text-muted)]", className)}
      >
        {message}
      </TableCell>
    </TableRow>
  );
}

const Table = Object.assign(TableRoot, {
  Table: TableElement,
  Head: TableHead,
  Body: TableBody,
  Row: TableRow,
  HeaderCell: TableHeaderCell,
  Cell: TableCell,
  EmptyRow: TableEmptyRow,
});

export default Table;
