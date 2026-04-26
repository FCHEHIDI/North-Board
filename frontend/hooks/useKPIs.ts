/**
 * useKPIs — React Query hook fetching all DAF Cockpit KPI data in parallel.
 * Returns treasury summary, AR aging, AP aging with stale-time of 30s.
 */
"use client";

import { useQueries } from "@tanstack/react-query";
import { fetchAgingReport, fetchTreasurySummary } from "@/lib/api";

export function useKPIs(isAuthReady: boolean = false) {
  const results = useQueries({
    queries: [
      {
        queryKey: ["treasury", "summary"],
        queryFn: fetchTreasurySummary,
        staleTime: 30_000,
        enabled: isAuthReady,
      },
      {
        queryKey: ["aging", "receivable"],
        queryFn: () => fetchAgingReport("receivable"),
        staleTime: 30_000,
        enabled: isAuthReady,
      },
      {
        queryKey: ["aging", "payable"],
        queryFn: () => fetchAgingReport("payable"),
        staleTime: 30_000,
        enabled: isAuthReady,
      },
    ],
  });

  const [treasury, arAging, apAging] = results;

  const isLoading = results.some((r) => r.isLoading);
  const isError = results.some((r) => r.isError);

  return {
    treasury: treasury.data,
    arAging: arAging.data,
    apAging: apAging.data,
    isLoading,
    isError,
  };
}
