"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiGet } from "@/lib/apiClient";

interface SecuritySummary {
  symbol: string;
  company_name: string;
  sector: string | null;
  result_type: "preferred" | "common";
  fi_type: string | null;
  rate_type: string | null;
  cy: number | null;
  is_suspended: boolean;
}

type BadgeConfig = { label: string; className: string };

function getTypeBadge(result: SecuritySummary): BadgeConfig {
  if (result.result_type === "common") {
    return {
      label: "Common",
      className:
        "rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-700 dark:bg-amber-900/40 dark:text-amber-400",
    };
  }
  const ft = (result.fi_type ?? "").toUpperCase();
  if (ft === "ETD") {
    return {
      label: "ETD",
      className:
        "rounded bg-violet-100 px-1.5 py-0.5 text-xs font-medium text-violet-700 dark:bg-violet-900/40 dark:text-violet-400",
    };
  }
  if (ft === "CONV") {
    return {
      label: "Conv",
      className:
        "rounded bg-teal-100 px-1.5 py-0.5 text-xs font-medium text-teal-700 dark:bg-teal-900/40 dark:text-teal-400",
    };
  }
  // PFD or anything else preferred
  return {
    label: "PFD",
    className:
      "rounded bg-blue-100 px-1.5 py-0.5 text-xs font-medium text-blue-700 dark:bg-blue-900/40 dark:text-blue-400",
  };
}

function getRateTypeBadge(rate_type: string | null): BadgeConfig | null {
  const rt = (rate_type ?? "").trim();
  if (rt === "Fix") {
    return {
      label: "Fixed",
      className:
        "rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-700 dark:text-slate-300",
    };
  }
  if (rt === "Float") {
    return {
      label: "Float",
      className:
        "rounded bg-cyan-100 px-1.5 py-0.5 text-xs font-medium text-cyan-700 dark:bg-cyan-900/40 dark:text-cyan-400",
    };
  }
  if (rt === "Fix-Float") {
    return {
      label: "Fix→Float",
      className:
        "rounded bg-orange-100 px-1.5 py-0.5 text-xs font-medium text-orange-700 dark:bg-orange-900/40 dark:text-orange-400",
    };
  }
  if (rt === "Fix-Reset") {
    return {
      label: "Fix-Reset",
      className:
        "rounded bg-yellow-100 px-1.5 py-0.5 text-xs font-medium text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-400",
    };
  }
  if (rt === "Special") {
    return {
      label: "Special",
      className:
        "rounded bg-pink-100 px-1.5 py-0.5 text-xs font-medium text-pink-700 dark:bg-pink-900/40 dark:text-pink-400",
    };
  }
  return null;
}

function useDebounce<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export default function GlobalSearch() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SecuritySummary[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const inputRef = useRef<HTMLInputElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const debouncedQuery = useDebounce(query.trim(), 250);

  const fetchResults = useCallback(async (q: string) => {
    if (q.length < 2) {
      setResults([]);
      setIsOpen(false);
      setHasSearched(false);
      return;
    }
    setLoading(true);
    try {
      const data = await apiGet<SecuritySummary[]>(
        `/api/securities/search?q=${encodeURIComponent(q)}&limit=10`,
      );
      setResults(data);
      setIsOpen(data.length > 0);
      setActiveIndex(-1);
      setHasSearched(true);
    } catch {
      setResults([]);
      setIsOpen(false);
      setHasSearched(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchResults(debouncedQuery);
  }, [debouncedQuery, fetchResults]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const navigateTo = useCallback(
    (result: SecuritySummary) => {
      setQuery("");
      setIsOpen(false);
      setResults([]);
      setHasSearched(false);
      const path =
        result.result_type === "common"
          ? `/stock/${result.symbol}`
          : `/security/${result.symbol}`;
      router.push(path);
    },
    [router],
  );

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, -1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (activeIndex >= 0 && results[activeIndex]) {
        // Arrow-key selection takes precedence
        navigateTo(results[activeIndex]);
      } else if (results.length > 0) {
        // Results showing but none highlighted — go to the first one
        navigateTo(results[0]);
      } else {
        // No results at all — fall back to screener search
        const q = query.trim();
        if (q.length > 0) {
          setQuery("");
          setIsOpen(false);
          setResults([]);
          setHasSearched(false);
          router.push(`/screener?search=${encodeURIComponent(q)}`);
        }
      }
    } else if (e.key === "Escape") {
      setIsOpen(false);
      inputRef.current?.blur();
    }
  };

  return (
    <div ref={containerRef} className="relative w-full">
      <div className="relative flex items-center">
        <span className="pointer-events-none absolute left-2.5 text-slate-400">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.35-4.35" />
          </svg>
        </span>
        <input
          ref={inputRef}
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          onFocus={() => {
            if (results.length > 0) setIsOpen(true);
          }}
          placeholder="Search symbol or name…"
          aria-label="Search securities"
          aria-autocomplete="list"
          aria-expanded={isOpen}
          aria-activedescendant={activeIndex >= 0 ? `search-option-${activeIndex}` : undefined}
          className="h-8 w-full min-w-[340px] max-w-[520px] rounded-lg border border-slate-300 bg-white pl-8 pr-3 text-sm text-slate-900 placeholder-slate-400 transition-all focus:min-w-[380px] focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder-slate-500 dark:focus:border-blue-400 dark:focus:ring-blue-400"
        />
        {loading && (
          <span className="pointer-events-none absolute right-2.5 text-slate-400">
            <svg
              className="h-3.5 w-3.5 animate-spin"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
              />
            </svg>
          </span>
        )}
      </div>

      {hasSearched && results.length === 0 && debouncedQuery.length >= 2 && !loading && (
        <ul className="absolute left-0 top-full z-50 mt-1 min-w-[280px] w-full max-w-[520px] rounded-lg border border-slate-200 bg-white py-2 shadow-lg dark:border-slate-700 dark:bg-slate-800">
          <li className="px-3 py-2 text-sm text-slate-500 dark:text-slate-400">
            No matching securities found. Press Enter to search the screener.
          </li>
        </ul>
      )}
      {isOpen && results.length > 0 && (
        <ul
          role="listbox"
          aria-label="Search suggestions"
          className="absolute left-0 top-full z-50 mt-1 max-h-72 min-w-[280px] w-full max-w-[520px] overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800"
        >
          {results.map((result, index) => {
            const badge = getTypeBadge(result);
            const rateBadge = result.result_type !== "common" ? getRateTypeBadge(result.rate_type) : null;
            return (
              <li
                key={result.symbol}
                id={`search-option-${index}`}
                role="option"
                aria-selected={activeIndex === index}
                onMouseEnter={() => setActiveIndex(index)}
                onMouseDown={(e) => {
                  e.preventDefault();
                  navigateTo(result);
                }}
                className={`flex cursor-pointer items-center justify-between gap-2 px-3 py-2 text-sm transition-colors ${
                  activeIndex === index
                    ? "bg-blue-50 dark:bg-slate-700"
                    : "hover:bg-slate-50 dark:hover:bg-slate-700/60"
                }`}
              >
                <div className="flex min-w-0 flex-col gap-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      {result.symbol}
                    </span>
                    <span className={badge.className}>{badge.label}</span>
                    {rateBadge && (
                      <span className={rateBadge.className}>{rateBadge.label}</span>
                    )}
                  </div>
                  <span className="truncate text-xs text-slate-500 dark:text-slate-400">
                    {result.company_name}
                  </span>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  {result.cy != null && (
                    <span className={`text-xs font-semibold ${result.is_suspended ? "text-red-500 line-through dark:text-red-400" : "text-green-600 dark:text-green-400"}`}>
                      {result.cy.toFixed(2)}%
                    </span>
                  )}
                  {result.is_suspended && (
                    <span className="rounded bg-red-100 px-1.5 py-0.5 text-xs font-medium text-red-600 dark:bg-red-900/40 dark:text-red-400">
                      Suspended
                    </span>
                  )}
                  {result.sector && (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500 dark:bg-slate-700 dark:text-slate-400">
                      {result.sector}
                    </span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
