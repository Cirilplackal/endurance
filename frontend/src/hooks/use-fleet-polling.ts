// Hook that loads the fleet and the sim clock on mount and refreshes the fleet every 5 seconds.
"use client";

import { useEffect } from "react";

import { useFleetStore } from "@/stores/fleet";
import { useSimClockStore } from "@/stores/sim-clock";

/** Refresh interval for battery, storage and status, in milliseconds. */
const REFRESH_INTERVAL_MS = 5000;

/** Starts polling the fleet while the calling component is mounted. */
export function useFleetPolling(): void {
  const refresh = useFleetStore((state) => state.refresh);

  useEffect(() => {
    const { syncLive } = useSimClockStore.getState();
    const load = () => {
      void refresh();
      // The backend clock is read once, and again only while no reading has succeeded.
      if (useSimClockStore.getState().liveAnchor === null) void syncLive();
    };
    load();
    const timer = setInterval(load, REFRESH_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [refresh]);
}
