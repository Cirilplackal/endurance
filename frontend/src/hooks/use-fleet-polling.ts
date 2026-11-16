// Hook that loads the fleet on mount and refreshes it every 5 seconds.
"use client";

import { useEffect } from "react";

import { useFleetStore } from "@/stores/fleet";

/** Refresh interval for battery, storage and status, in milliseconds. */
const REFRESH_INTERVAL_MS = 5000;

/** Starts polling the fleet while the calling component is mounted. */
export function useFleetPolling(): void {
  const refresh = useFleetStore((state) => state.refresh);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), REFRESH_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [refresh]);
}
