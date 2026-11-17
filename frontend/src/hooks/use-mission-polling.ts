// Hook that loads the missions on mount and refreshes the open one every 2 seconds, unless its event stream is up.
"use client";

import { useEffect } from "react";

import { isEndState } from "@/lib/missions";
import { selectOpenMission, useMissionStore } from "@/stores/missions";

/** Refresh interval for the open mission, in milliseconds. Live events replace this in Sprint 5. */
const REFRESH_INTERVAL_MS = 2_000;

/** Loads the list once and polls the open mission until it ends, while its event stream is down. */
export function useMissionPolling(): void {
  const loadList = useMissionStore((state) => state.loadList);
  const refreshOpen = useMissionStore((state) => state.refreshOpen);
  const openId = useMissionStore((state) => state.openId);
  const streaming = useMissionStore((state) => state.streaming);
  const status = useMissionStore((state) => selectOpenMission(state)?.status);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  // The event stream does the work while it is connected; this is the fallback.
  const polling = openId !== null && !streaming && (status === undefined || !isEndState(status));
  useEffect(() => {
    if (!polling) return undefined;
    const timer = setInterval(() => void refreshOpen(), REFRESH_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [polling, openId, refreshOpen]);
}
