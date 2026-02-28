"use client";

import { useEffect, useMemo, useState } from "react";
import { apiGet } from "@/lib/apiClient";

type Security = {
  id: number;
  symbol: string;
  company_name: string;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  security_type: string | null;
  exchange: string | null;
  sector: string | null;
  is_cumulative: boolean;
  frequency: number | null;
};

type SortKey = keyof Security;
type SortOrder = "asc" | "desc";

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "symbol", label: "Symbol" },
  { key: "company_name", label: "Company" },
  { key: "par", label: "Par" },
  { key: "coupon", label: "Coupon" },
  { key: "annual_amount", label: "Annual Amount" },
  { key: "security_type", label: "Type" },
  { key: "exchange", label: "Exchange" },
  { key: "sector", label: "Sector" },
  { key: "is_cumulative", label: "Cumulative" },
  { key: "frequency", label: "Frequency" },
];

function getSortValue(s: Security, key: SortKey): string | number | boolean {
  const v = s[key];
  if (v === null || v === undefined) return "";
  return v;
}

export default function ScreenerPage() {
  const [securities, setSecurities] = useState<Security[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortColumn, setSortColumn] = useState<SortKey>("symbol");
  const [sortOrder, setSortOrder] = useState<SortOrder>("asc");
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    apiGet<Security[]>("/api/securities")
      .then(setSecurities)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, []);

  const filteredAndSortedSecurities = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? securities.filter(
          (s) =>
            s.symbol.toLowerCase().includes(q) || s.company_name.toLowerCase().includes(q)
        )
      : securities;
    return [...filtered].sort((a, b) => {
      const va = getSortValue(a, sortColumn);
      const vb = getSortValue(b, sortColumn);
      const cmp =
        typeof va === "number" && typeof vb === "number"
          ? va - vb
          : String(va).localeCompare(String(vb), undefined, { numeric: true });
      return sortOrder === "asc" ? cmp : -cmp;
    });
  }, [securities, searchQuery, sortColumn, sortOrder]);

  const handleSort = (key: SortKey) => {
    if (sortColumn === key) {
      setSortOrder((o) => (o === "asc" ? "desc" : "asc"));
    } else {
      setSortColumn(key);
      setSortOrder("asc");
    }
  };

  if (loading) return <main className="p-6 text-slate-300">Loading...</main>;
  if (error) return <main className="p-6 text-red-400">Error: {error}</main>;

  return (
    <main className="p-6">
      <h1 className="mb-6 text-2xl font-bold">Screener</h1>
      <div className="mb-4">
        <input
          type="search"
          placeholder="Search by symbol or company name..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="w-full max-w-md rounded-lg border border-slate-600 bg-slate-800 px-4 py-2 text-slate-200 placeholder-slate-500 focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
          aria-label="Search securities by symbol or company name"
        />
      </div>
      <div className="overflow-x-auto rounded-lg border border-slate-700">
        <table className="w-full border-collapse">
          <thead>
            <tr className="border-b border-slate-700 bg-slate-800">
              {COLUMNS.map(({ key, label }) => (
                <th
                  key={key}
                  className="cursor-pointer select-none px-4 py-3 text-left text-sm font-semibold text-slate-200 transition-colors hover:bg-slate-700 hover:text-white"
                  onClick={() => handleSort(key)}
                >
                  <span className="inline-flex items-center gap-1">
                    {label}
                    {sortColumn === key && (
                      <span className="text-slate-400" aria-hidden>
                        {sortOrder === "asc" ? "↑" : "↓"}
                      </span>
                    )}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {filteredAndSortedSecurities.map((s, i) => (
              <tr
                key={s.id}
                className={`border-b border-slate-700/50 transition-colors hover:bg-slate-700/50 ${
                  i % 2 === 0 ? "bg-slate-900/50" : "bg-slate-800/50"
                }`}
              >
                {COLUMNS.map(({ key }) => {
                  const v = s[key];
                  const display =
                    typeof v === "boolean" ? (v ? "Yes" : "No") : v === null || v === undefined ? "—" : String(v);
                  return (
                    <td key={key} className="px-4 py-3 text-sm text-slate-200">
                      {display}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
