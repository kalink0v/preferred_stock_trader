"use client";

import * as d3 from "d3";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { apiGet } from "@/lib/apiClient";

type CommonStockMapItem = {
  common_stock_symbol: string;
  company_name: string | null;
  gics_industry: string | null;
  common_stock_price: number | null;
  common_stock_change_pct: number | null;
  market_cap: number | null;
  preferred_count: number;
  avg_preferred_cy: number | null;
  avg_preferred_ytw: number | null;
};

type CommonStockMapResponse = {
  data: CommonStockMapItem[];
};

type ColorMode = "change_pct" | "avg_preferred_cy";
type SizeMode = "market_cap" | "preferred_count";

type TreemapDatum = {
  name: string;
  children?: TreemapDatum[];
  stock?: CommonStockMapItem;
};

type TreemapLayout = {
  groups: d3.HierarchyRectangularNode<TreemapDatum>[];
  leaves: d3.HierarchyRectangularNode<TreemapDatum>[];
};

type TooltipState = {
  stock: CommonStockMapItem;
  x: number;
  y: number;
} | null;

const SAMPLE_MAP_DATA: CommonStockMapItem[] = [
  {
    common_stock_symbol: "ABR",
    company_name: "Arbor Realty Trust, Inc.",
    gics_industry: "REIT - Mortgage",
    common_stock_price: 14.52,
    common_stock_change_pct: 1.25,
    market_cap: 1_800_000_000,
    preferred_count: 3,
    avg_preferred_cy: 8.39,
    avg_preferred_ytw: 8.4,
  },
  {
    common_stock_symbol: "NLY",
    company_name: "Annaly Capital Management, Inc.",
    gics_industry: "REIT - Mortgage",
    common_stock_price: 19.14,
    common_stock_change_pct: -0.54,
    market_cap: 11_200_000_000,
    preferred_count: 4,
    avg_preferred_cy: 8.05,
    avg_preferred_ytw: 7.92,
  },
  {
    common_stock_symbol: "BAC",
    company_name: "Bank of America Corporation",
    gics_industry: "Banks - Diversified",
    common_stock_price: 41.78,
    common_stock_change_pct: 0.62,
    market_cap: 322_000_000_000,
    preferred_count: 7,
    avg_preferred_cy: 6.44,
    avg_preferred_ytw: 6.21,
  },
  {
    common_stock_symbol: "DUK",
    company_name: "Duke Energy Corporation",
    gics_industry: "Utilities - Regulated Electric",
    common_stock_price: 112.37,
    common_stock_change_pct: -0.17,
    market_cap: 87_500_000_000,
    preferred_count: 2,
    avg_preferred_cy: 5.83,
    avg_preferred_ytw: 5.74,
  },
  {
    common_stock_symbol: "NEE",
    company_name: "NextEra Energy, Inc.",
    gics_industry: "Utilities - Regulated Electric",
    common_stock_price: 66.84,
    common_stock_change_pct: 1.91,
    market_cap: 137_000_000_000,
    preferred_count: 2,
    avg_preferred_cy: 6.12,
    avg_preferred_ytw: 6.05,
  },
];

const CHANGE_SCALE = d3
  .scaleLinear<string>()
  .domain([-3, 0, 3])
  .range(["#7f1d1d", "#6b7280", "#14532d"])
  .clamp(true);

const CY_SCALE = d3
  .scaleLinear<string>()
  .domain([0, 15])
  .range(["#bfdbfe", "#1d4ed8"])
  .clamp(true);

const DEFAULT_MAP_HEIGHT = 680;

function formatPrice(value: number | null | undefined): string {
  if (value == null) return "—";
  return `$${value.toFixed(2)}`;
}

function formatPercent(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${value.toFixed(2)}%`;
}

function formatMarketCap(value: number | null | undefined): string {
  if (value == null) return "—";
  if (value >= 1e12) return `$${(value / 1e12).toFixed(2)}T`;
  if (value >= 1e9) return `$${(value / 1e9).toFixed(2)}B`;
  if (value >= 1e6) return `$${(value / 1e6).toFixed(2)}M`;
  return `$${value.toFixed(0)}`;
}

function formatTileMetric(stock: CommonStockMapItem, colorMode: ColorMode): string {
  if (colorMode === "avg_preferred_cy") {
    return stock.avg_preferred_cy == null ? "CY —" : `CY ${stock.avg_preferred_cy.toFixed(1)}%`;
  }
  if (stock.common_stock_change_pct == null) {
    return "—";
  }
  const sign = stock.common_stock_change_pct >= 0 ? "+" : "";
  return `${sign}${stock.common_stock_change_pct.toFixed(1)}%`;
}

function getSizeValue(stock: CommonStockMapItem, sizeMode: SizeMode): number {
  if (sizeMode === "preferred_count") {
    return Math.max(stock.preferred_count, 1);
  }
  return Math.max(stock.market_cap ?? 0, 1);
}

function getColorValue(stock: CommonStockMapItem, colorMode: ColorMode): number | null {
  return colorMode === "avg_preferred_cy" ? stock.avg_preferred_cy : stock.common_stock_change_pct;
}

function getTileColor(stock: CommonStockMapItem, colorMode: ColorMode): string {
  const value = getColorValue(stock, colorMode);
  if (value == null) {
    return "#6b7280";
  }
  return colorMode === "avg_preferred_cy" ? CY_SCALE(value) : CHANGE_SCALE(value);
}

function getTextColor(backgroundColor: string): string {
  const hex = backgroundColor.replace("#", "");
  if (hex.length !== 6) {
    return "#f8fafc";
  }
  const r = parseInt(hex.slice(0, 2), 16);
  const g = parseInt(hex.slice(2, 4), 16);
  const b = parseInt(hex.slice(4, 6), 16);
  const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
  return luminance > 0.62 ? "#0f172a" : "#f8fafc";
}

function useElementWidth<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;

    const update = () => {
      setWidth(element.clientWidth);
    };

    update();

    const observer = new ResizeObserver(() => update());
    observer.observe(element);

    return () => {
      observer.disconnect();
    };
  }, []);

  return { ref, width };
}

function buildTreemapLayout(
  data: CommonStockMapItem[],
  width: number,
  height: number,
  sizeMode: SizeMode
): TreemapLayout {
  if (width <= 0 || height <= 0 || data.length === 0) {
    return { groups: [], leaves: [] };
  }

  const grouped = d3.group(data, (item) => item.gics_industry?.trim() || "Unclassified");
  const rootDatum: TreemapDatum = {
    name: "root",
    children: Array.from(grouped.entries())
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([industry, stocks]) => ({
        name: industry,
        children: stocks
          .slice()
          .sort((left, right) => right.preferred_count - left.preferred_count)
          .map((stock) => ({
            name: stock.common_stock_symbol,
            stock,
          })),
      })),
  };

  const root = d3
    .hierarchy<TreemapDatum>(rootDatum)
    .sum((node) => (node.stock ? getSizeValue(node.stock, sizeMode) : 0))
    .sort((left, right) => (right.value ?? 0) - (left.value ?? 0));

  const layoutRoot = d3
    .treemap<TreemapDatum>()
    .tile(d3.treemapSquarify.ratio(1))
    .size([width, height])
    .round(true)
    .paddingOuter(4)
    .paddingTop((node) => (node.depth === 1 ? 28 : 0))
    .paddingInner(2)(root);

  return {
    groups: layoutRoot.children ?? [],
    leaves: layoutRoot.leaves().filter((node) => Boolean(node.data.stock)),
  };
}

export default function CommonStockTreemap() {
  const { ref, width } = useElementWidth<HTMLDivElement>();

  const [mapData, setMapData] = useState<CommonStockMapItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [usingSampleData, setUsingSampleData] = useState(false);
  const [colorMode, setColorMode] = useState<ColorMode>("change_pct");
  const [sizeMode, setSizeMode] = useState<SizeMode>("market_cap");
  const [tooltip, setTooltip] = useState<TooltipState>(null);
  const [viewportWidth, setViewportWidth] = useState(1440);

  const fetchMapData = useCallback(async () => {
    setLoading(true);
    setError(null);
    setTooltip(null);

    try {
      const response = await apiGet<CommonStockMapResponse>("/api/maps/common-stocks");
      if (response.data.length === 0) {
        setMapData(SAMPLE_MAP_DATA);
        setUsingSampleData(true);
        setError("Live map data returned empty, so a 5-tile demo treemap is being shown.");
        return;
      }

      setMapData(response.data);
      setUsingSampleData(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      setMapData(SAMPLE_MAP_DATA);
      setUsingSampleData(true);
      setError(`Live map data could not be loaded (${message}). Showing a 5-tile demo treemap instead.`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchMapData();
  }, [fetchMapData]);

  useEffect(() => {
    const updateViewportWidth = () => {
      setViewportWidth(window.innerWidth);
    };
    updateViewportWidth();
    window.addEventListener("resize", updateViewportWidth);
    return () => {
      window.removeEventListener("resize", updateViewportWidth);
    };
  }, []);

  const height = width > 0 ? Math.max(540, Math.min(820, Math.round(width * 0.58))) : DEFAULT_MAP_HEIGHT;
  const activeData = mapData.length > 0 ? mapData : SAMPLE_MAP_DATA;

  const layout = useMemo(
    () => buildTreemapLayout(activeData, Math.max(width, 320), height, sizeMode),
    [activeData, width, height, sizeMode]
  );

  const quoteCoverage = mapData.filter((item) => item.common_stock_change_pct != null).length;
  const marketCapCoverage = mapData.filter((item) => item.market_cap != null).length;
  const industryCount = new Set(activeData.map((item) => item.gics_industry?.trim() || "Unclassified")).size;

  return (
    <section className="space-y-5">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div className="rounded-xl border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-5 py-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-[var(--ds-text-primary)]">Common Stock Heatmap</h2>
              <p className="mt-1 text-sm text-[var(--ds-text-muted)]">
                One tile per parent company, grouped by GICS industry and linked to the common-stock detail page.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void fetchMapData()}
              className="rounded-md border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--ds-text-secondary)] transition hover:bg-[var(--ds-bg-input)]"
            >
              Refresh
            </button>
          </div>

          <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <label className="block">
              <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">
                Color By
              </span>
              <select
                value={colorMode}
                onChange={(event) => setColorMode(event.target.value as ColorMode)}
                className="w-full rounded-md border border-[var(--ds-border-muted)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-primary)] outline-none transition focus:border-[var(--ds-text-accent)]"
              >
                <option value="change_pct">Change %</option>
                <option value="avg_preferred_cy">Avg Preferred CY</option>
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">
                Size By
              </span>
              <select
                value={sizeMode}
                onChange={(event) => setSizeMode(event.target.value as SizeMode)}
                className="w-full rounded-md border border-[var(--ds-border-muted)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-primary)] outline-none transition focus:border-[var(--ds-text-accent)]"
              >
                <option value="market_cap">Market Cap</option>
                <option value="preferred_count">Preferred Issue Count</option>
              </select>
            </label>

            <div className="rounded-md border border-[var(--ds-border-muted)] bg-[var(--ds-bg-input)] px-3 py-2">
              <div className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">Coverage</div>
              <div className="mt-1 text-sm text-[var(--ds-text-secondary)]">
                {activeData.length} companies across {industryCount} industries
              </div>
            </div>

            <div className="rounded-md border border-[var(--ds-border-muted)] bg-[var(--ds-bg-input)] px-3 py-2">
              <div className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">Legend</div>
              <div className="mt-2 flex items-center gap-2 text-xs text-[var(--ds-text-secondary)]">
                {colorMode === "change_pct" ? (
                  <>
                    <span>-3%</span>
                    <div className="h-2 flex-1 rounded bg-gradient-to-r from-red-900 via-slate-500 to-green-900" />
                    <span>+3%</span>
                  </>
                ) : (
                  <>
                    <span>0%</span>
                    <div className="h-2 flex-1 rounded bg-gradient-to-r from-blue-200 to-blue-700" />
                    <span>15%+</span>
                  </>
                )}
              </div>
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-md border border-[var(--ds-status-warning)]/50 bg-[var(--ds-status-warning)]/10 px-3 py-2 text-sm text-[var(--ds-status-warning)]">
              {error}
            </div>
          )}

          {!usingSampleData && mapData.length > 0 && quoteCoverage === 0 && (
            <div className="mt-4 rounded-md border border-[var(--ds-border-muted)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-secondary)]">
              Live quote fields are currently unavailable, so change-based coloring may appear neutral.
            </div>
          )}

          {!usingSampleData && mapData.length > 0 && sizeMode === "market_cap" && marketCapCoverage === 0 && (
            <div className="mt-4 rounded-md border border-[var(--ds-border-muted)] bg-[var(--ds-bg-input)] px-3 py-2 text-sm text-[var(--ds-text-secondary)]">
              Market-cap sizing is currently missing from the live feed. Switch to preferred-issue count for a more informative layout.
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-5 py-4">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">How To Read It</h3>
          <ul className="mt-3 space-y-3 text-sm text-[var(--ds-text-secondary)]">
            <li>Each tile is a unique parent common stock.</li>
            <li>Industries are grouped into larger treemap blocks.</li>
            <li>Hover to see quote, yield, and preferred-issue details.</li>
            <li>
              Click a tile to open the common-stock page at <code>/stock/SYMBOL</code>.
            </li>
          </ul>
        </div>
      </div>

      <div className="rounded-xl border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-3 py-3 sm:px-4">
        <div
          ref={ref}
          className="relative w-full overflow-hidden rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-page)]"
          style={{ height }}
        >
          {loading && mapData.length === 0 ? (
            <div className="grid h-full place-items-center text-sm text-[var(--ds-text-muted)]">
              Loading common-stock map data...
            </div>
          ) : (
            <>
              {layout.groups.map((group) => (
                <div
                  key={group.data.name}
                  className="pointer-events-none absolute rounded-md border border-[var(--ds-border-muted)]/80 bg-[var(--ds-bg-input)]/30"
                  style={{
                    left: group.x0,
                    top: group.y0,
                    width: Math.max(group.x1 - group.x0, 0),
                    height: Math.max(group.y1 - group.y0, 0),
                    transition: "all 500ms ease",
                  }}
                >
                  <div className="truncate px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                    {group.data.name}
                  </div>
                </div>
              ))}

              {layout.leaves.map((leaf) => {
                const stock = leaf.data.stock;
                if (!stock) return null;

                const tileWidth = Math.max(leaf.x1 - leaf.x0, 0);
                const tileHeight = Math.max(leaf.y1 - leaf.y0, 0);
                const backgroundColor = getTileColor(stock, colorMode);
                const textColor = getTextColor(backgroundColor);
                const showText = tileWidth >= 72 && tileHeight >= 42;
                const showSecondary = tileWidth >= 110 && tileHeight >= 62;
                const showTertiary = tileWidth >= 150 && tileHeight >= 88;

                return (
                  <Link
                    key={stock.common_stock_symbol}
                    href={`/stock/${stock.common_stock_symbol}`}
                    className="absolute block overflow-hidden rounded-[3px] border border-black/20 shadow-sm"
                    style={{
                      left: leaf.x0,
                      top: leaf.y0,
                      width: tileWidth,
                      height: tileHeight,
                      backgroundColor,
                      color: textColor,
                      transition: "all 500ms ease, background-color 500ms ease",
                    }}
                    title={`${stock.common_stock_symbol} • ${stock.company_name ?? "Unknown company"}`}
                    onMouseEnter={(event) => {
                      setTooltip({ stock, x: event.clientX, y: event.clientY });
                    }}
                    onMouseMove={(event) => {
                      setTooltip({ stock, x: event.clientX, y: event.clientY });
                    }}
                    onMouseLeave={() => setTooltip(null)}
                  >
                    <div className="flex h-full flex-col justify-between p-2">
                      {showText ? (
                        <>
                          <div className="truncate text-sm font-bold tracking-wide">
                            {stock.common_stock_symbol}
                          </div>
                          {showSecondary && (
                            <div className="truncate text-xs font-medium opacity-90">
                              {formatTileMetric(stock, colorMode)}
                            </div>
                          )}
                          {showTertiary && (
                            <div className="truncate text-[11px] opacity-80">
                              {stock.company_name ?? "Unknown company"}
                            </div>
                          )}
                        </>
                      ) : null}
                    </div>
                  </Link>
                );
              })}
            </>
          )}
        </div>
      </div>

      {tooltip && (
        <div
          className="pointer-events-none fixed z-50 w-[260px] rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/95 px-3 py-2 shadow-2xl"
          style={{
            left: Math.min(tooltip.x + 16, viewportWidth - 280),
            top: Math.max(tooltip.y + 16, 16),
          }}
        >
          <div className="flex items-center justify-between gap-3">
            <div className="font-mono text-base font-semibold text-[var(--ds-text-primary)]">
              {tooltip.stock.common_stock_symbol}
            </div>
            <div className="text-xs text-[var(--ds-text-muted)]">
              {tooltip.stock.gics_industry ?? "Unclassified"}
            </div>
          </div>
          <div className="mt-1 truncate text-sm text-[var(--ds-text-secondary)]">
            {tooltip.stock.company_name ?? "Unknown company"}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
            <div>
              <div className="text-[var(--ds-text-muted)]">Price</div>
              <div className="text-[var(--ds-text-secondary)]">{formatPrice(tooltip.stock.common_stock_price)}</div>
            </div>
            <div>
              <div className="text-[var(--ds-text-muted)]">Change %</div>
              <div className="text-[var(--ds-text-secondary)]">{formatPercent(tooltip.stock.common_stock_change_pct)}</div>
            </div>
            <div>
              <div className="text-[var(--ds-text-muted)]">Market Cap</div>
              <div className="text-[var(--ds-text-secondary)]">{formatMarketCap(tooltip.stock.market_cap)}</div>
            </div>
            <div>
              <div className="text-[var(--ds-text-muted)]">Preferred Count</div>
              <div className="text-[var(--ds-text-secondary)]">{tooltip.stock.preferred_count}</div>
            </div>
            <div>
              <div className="text-[var(--ds-text-muted)]">Avg Preferred CY</div>
              <div className="text-[var(--ds-text-secondary)]">{formatPercent(tooltip.stock.avg_preferred_cy)}</div>
            </div>
            <div>
              <div className="text-[var(--ds-text-muted)]">Avg Preferred YTW</div>
              <div className="text-[var(--ds-text-secondary)]">{formatPercent(tooltip.stock.avg_preferred_ytw)}</div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
