// Hook that loads hotspots on mount and refreshes them every 60 seconds.
"use client";

import { useEffect } from "react";

import { useHotspotStore } from "@/stores/hotspots";

/** Refresh interval for hotspots, in milliseconds. The backend refetches FIRMS at most every 15 minutes. */
const REFRESH_INTERVAL_MS = 60_000;

/** Starts polling hotspots while the calling component is mounted. */
export function useHotspotPolling(): void {
  const refresh = useHotspotStore((state) => state.refresh);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), REFRESH_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [refresh]);
}
