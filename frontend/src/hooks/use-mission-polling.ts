// Hook that loads the missions on mount and refreshes the open one every 2 seconds.
"use client";

import { useEffect } from "react";

import { isEndState } from "@/lib/missions";
import { selectOpenMission, useMissionStore } from "@/stores/missions";

/** Refresh interval for the open mission, in milliseconds. Live events replace this in Sprint 5. */
const REFRESH_INTERVAL_MS = 2_000;

/** Loads the list once and polls the open mission until it reaches an end state. */
export function useMissionPolling(): void {
  const loadList = useMissionStore((state) => state.loadList);
  const refreshOpen = useMissionStore((state) => state.refreshOpen);
  const openId = useMissionStore((state) => state.openId);
  const status = useMissionStore((state) => selectOpenMission(state)?.status);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const polling = openId !== null && (status === undefined || !isEndState(status));
  useEffect(() => {
    if (!polling) return undefined;
    const timer = setInterval(() => void refreshOpen(), REFRESH_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [polling, openId, refreshOpen]);
}
