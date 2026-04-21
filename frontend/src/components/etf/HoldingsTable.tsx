"use client";

import Link from "next/link";
import { Badge, Table } from "@/components/ui";
import type { HoldingRowApi, SortableColumn } from "@/components/etf/etfTypes";
import {
  formatDeltaCompact,
  formatMarketValue,
  formatPct,
  formatPrice,
  formatShares,
} from "@/components/etf/etfFormatters";

const COLUMNS: { key: SortableColumn; label: string; align?: "right" }[] = [
  { key: "symbol", label: "Symbol" },
  { key: "company_name", label: "Company" },
  { key: "sector", label: "Sector" },
  { key: "shares", label: "Shares", align: "right" },
  { key: "shares_delta", label: "Δ Shares", align: "right" },
  { key: "shares_delta_pct", label: "Δ %", align: "right" },
  { key: "weight_pct", label: "Weight %", align: "right" },
  { key: "market_value", label: "Market Value", align: "right" },
  { key: "last", label: "Last", align: "right" },
  { key: "cy", label: "CY", align: "right" },
];

function SortButton({
  active,
  asc,
  label,
  align,
  onClick,
}: {
  active: boolean;
  asc: boolean;
  label: string;
  align?: "right";
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-0.5 font-medium text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)] ${
        align === "right" ? "w-full justify-end" : ""
      }`}
    >
      <span>{label}</span>
      <span className="text-[10px] opacity-70" aria-hidden>
        {active ? (asc ? "▲" : "▼") : "◇"}
      </span>
    </button>
  );
}

function IconButton({
  title,
  onClick,
  children,
}: {
  title: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      onClick={onClick}
      className="rounded border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] p-2 text-[var(--ds-text-accent)] shadow-sm transition-all hover:border-[var(--ds-text-accent)] hover:bg-[var(--ds-bg-card)] hover:shadow-md active:scale-95"
    >
      {children}
    </button>
  );
}

export default function HoldingsTable({
  rows,
  sort,
  order,
  onSortChange,
  highlightedSymbol,
  selectedEtf,
  onChartClick,
  onCrossEtfClick,
  searchQuery,
  totalHoldings,
  snapshotDate,
}: {
  rows: HoldingRowApi[];
  sort: SortableColumn;
  order: "asc" | "desc";
  onSortChange: (col: SortableColumn) => void;
  highlightedSymbol: string | null;
  selectedEtf: string;
  onChartClick: (symbol: string) => void;
  onCrossEtfClick: (symbol: string) => void;
  searchQuery: string;
  totalHoldings: number;
  snapshotDate: string;
}) {
  const asc = order === "asc";

  function headerClick(col: SortableColumn) {
    onSortChange(col);
  }

  return (
    <>
      <div className="overflow-x-auto">
        <Table hoverable className="min-w-[1040px]">
          <Table.Table>
            <Table.Head>
              <Table.Row>
                {COLUMNS.map((c) => (
                  <Table.HeaderCell
                    key={c.key}
                    className={c.align === "right" ? "text-right" : ""}
                  >
                    <SortButton
                      label={c.label}
                      align={c.align}
                      active={sort === c.key}
                      asc={asc}
                      onClick={() => headerClick(c.key)}
                    />
                  </Table.HeaderCell>
                ))}
                <Table.HeaderCell className="w-20 text-center">Actions</Table.HeaderCell>
              </Table.Row>
            </Table.Head>
            <Table.Body>
              {rows.length === 0 ? (
                <Table.EmptyRow
                  message={
                    searchQuery
                      ? `No holdings match "${searchQuery}".`
                      : "No holdings for this ETF on the snapshot date."
                  }
                  colSpan={12}
                />
              ) : (
                rows.map((row, idx) => {
                  const muted = row.is_cash;
                  const rowCls =
                    highlightedSymbol === row.symbol
                      ? "bg-[var(--ds-bg-card-elevated)] ring-1 ring-[var(--ds-text-accent)]"
                      : "";
                  return (
                    <Table.Row
                      key={`${row.symbol}-${idx}`}
                      id={`etf-holding-${row.symbol}`}
                      className={`${rowCls} ${muted ? "text-[var(--ds-text-muted)]" : ""}`}
                    >
                      <Table.Cell>
                        <span className="inline-flex items-center gap-1.5">
                          <Link
                            href={`/security/${row.symbol}`}
                            className={`font-mono font-semibold hover:underline hover:text-[var(--ds-text-accent)] ${
                              muted ? "text-[var(--ds-text-muted)]" : "text-[var(--ds-text-primary)]"
                            }`}
                          >
                            {row.symbol}
                          </Link>
                          {row.is_cash && (
                            <Badge variant="neutral" className="text-[9px] px-1 py-0">
                              cash
                            </Badge>
                          )}
                        </span>
                      </Table.Cell>
                      <Table.Cell className="max-w-[200px] truncate">
                        {row.company_name || "—"}
                      </Table.Cell>
                      <Table.Cell>
                        <Badge variant="category">{row.sector || "—"}</Badge>
                      </Table.Cell>
                      <Table.Cell className="text-right tabular-nums">
                        {formatShares(row.shares)}
                      </Table.Cell>
                      <Table.Cell
                        className={`text-right tabular-nums text-sm font-medium ${
                          row.shares_delta != null && row.shares_delta > 0
                            ? "text-[var(--ds-financial-gain)]"
                            : row.shares_delta != null && row.shares_delta < 0
                              ? "text-[var(--ds-financial-loss)]"
                              : "text-[var(--ds-text-muted)]"
                        }`}
                      >
                        {row.shares_delta != null ? formatDeltaCompact(row.shares_delta) : "—"}
                      </Table.Cell>
                      <Table.Cell className="text-right tabular-nums text-sm">
                        {row.shares_delta_pct != null ? formatPct(row.shares_delta_pct) : "—"}
                      </Table.Cell>
                      <Table.Cell className="text-right tabular-nums">
                        {formatPct(row.weight_pct)}
                      </Table.Cell>
                      <Table.Cell className="text-right tabular-nums">
                        {formatMarketValue(row.market_value)}
                      </Table.Cell>
                      <Table.Cell className="text-right tabular-nums">
                        {formatPrice(row.last)}
                      </Table.Cell>
                      <Table.Cell className="text-right tabular-nums">
                        {formatPct(row.cy)}
                      </Table.Cell>
                      <Table.Cell className="text-center">
                        <div className="flex items-center justify-center gap-1">
                          <IconButton
                            title={`History: ${row.symbol} in ${selectedEtf}`}
                            onClick={() => onChartClick(row.symbol)}
                          >
                            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M3 3v18h18" />
                              <path strokeLinecap="round" strokeLinejoin="round" d="M7 16l4-6 4 4 4-6" />
                            </svg>
                          </IconButton>
                          <IconButton
                            title={`Cross-ETF: ${row.symbol} across all ETFs`}
                            onClick={() => onCrossEtfClick(row.symbol)}
                          >
                            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M3 10h18M3 6h18M3 14h18M3 18h18M7 3v18M12 3v18" />
                            </svg>
                          </IconButton>
                        </div>
                      </Table.Cell>
                    </Table.Row>
                  );
                })
              )}
            </Table.Body>
          </Table.Table>
        </Table>
      </div>
      <div className="border-t border-[var(--ds-border-default)] px-4 py-3">
        <p className="text-sm text-[var(--ds-text-secondary)]">
          Snapshot: <strong>{snapshotDate}</strong>
          {" · "}
          {searchQuery ? (
            <>
              Showing <strong>{rows.length}</strong> of <strong>{totalHoldings}</strong> holdings matching &ldquo;
              {searchQuery}&rdquo;
            </>
          ) : (
            <>
              Total holdings: <strong>{totalHoldings}</strong>
            </>
          )}
        </p>
        <p className="mt-1 text-xs text-[var(--ds-text-muted)]">
          Share delta vs previous snapshot —{" "}
          <span className="font-medium text-[var(--ds-financial-gain)]">green = increase</span>
          {", "}
          <span className="font-medium text-[var(--ds-financial-loss)]">red = decrease</span>
        </p>
      </div>
    </>
  );
}
