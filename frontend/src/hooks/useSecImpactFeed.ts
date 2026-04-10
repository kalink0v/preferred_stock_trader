"use client";

import { useEffect, useRef, useState } from "react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import type { SecFilingListItem } from "@/components/SecFilingsTable";

export type SecImpactFeedResponse = {
  total: number;
  limit: number;
  offset: number;
  filings: SecFilingListItem[];
};

export function useSecImpactFeed({
  accessToken,
  enabled = true,
  limit = 50,
  refetchInterval,
}: {
  accessToken?: string | null;
  enabled?: boolean;
  limit?: number;
  /** Auto-refetch interval in milliseconds. Omit or pass 0 to disable. */
  refetchInterval?: number;
}) {
  const [data, setData] = useState<SecImpactFeedResponse | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!enabled) {
      setData(null);
      setLoading(false);
      setError(null);
      return;
    }

    let cancelled = false;

    async function fetchFeed() {
      if (!cancelled) setError(null);
      try {
        const response = await apiGet<SecImpactFeedResponse>(
          `/api/sec-filings/impact-feed?limit=${limit}`,
          { headers: buildAuthHeaders(accessToken ?? undefined) },
        );
        if (!cancelled) setData(response);
      } catch (err: unknown) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    setLoading(true);
    fetchFeed();

    if (refetchInterval && refetchInterval > 0) {
      intervalRef.current = setInterval(fetchFeed, refetchInterval);
    }

    return () => {
      cancelled = true;
      if (intervalRef.current !== null) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [accessToken, enabled, limit, refetchInterval]);

  return { data, loading, error };
}
