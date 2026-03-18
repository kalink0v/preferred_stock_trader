"use client";

import { useEffect, useState } from "react";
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
}: {
  accessToken?: string | null;
  enabled?: boolean;
  limit?: number;
}) {
  const [data, setData] = useState<SecImpactFeedResponse | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) {
      setData(null);
      setLoading(false);
      setError(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    apiGet<SecImpactFeedResponse>(`/api/sec-filings/impact-feed?limit=${limit}`, {
      headers: buildAuthHeaders(accessToken ?? undefined),
    })
      .then((response) => {
        if (!cancelled) {
          setData(response);
        }
      })
      .catch((err: Error) => {
        if (!cancelled) {
          setError(err.message);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [accessToken, enabled, limit]);

  return { data, loading, error };
}
