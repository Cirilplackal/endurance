// Fleet store: the satellites, the selection and the backend link, refreshed from the API.
import { create } from "zustand";

import { ApiError, getFleet, getHealth } from "@/lib/api";
import type { FleetResponse } from "@/types/fleet";

/** Whether the backend and its database answer. */
export type LinkStatus = "checking" | "nominal" | "down";

interface FleetState {
  fleet: FleetResponse | null;
  selectedSatelliteId: number | null;
  link: LinkStatus;
  loading: boolean;
  // One line for the operator; null when the last fetch worked.
  error: string | null;
  refresh: () => Promise<void>;
  select: (id: number | null) => void;
}

/** Zustand store for fleet data. Components read it; `useFleetPolling` refreshes it. */
export const useFleetStore = create<FleetState>((set, get) => ({
  fleet: null,
  selectedSatelliteId: null,
  link: "checking",
  loading: false,
  error: null,

  async refresh() {
    set({ loading: true });
    const [health, fleet] = await Promise.allSettled([getHealth(), getFleet()]);

    const link: LinkStatus =
      health.status === "fulfilled" && health.value.db === "ok" ? "nominal" : "down";
    if (fleet.status === "fulfilled") {
      const selected = get().selectedSatelliteId;
      const stillThere = fleet.value.satellites.some((s) => s.id === selected);
      set({
        fleet: fleet.value,
        link,
        loading: false,
        error: null,
        selectedSatelliteId: stillThere ? selected : null,
      });
    } else {
      const reason = fleet.reason;
      const detail = reason instanceof ApiError && reason.code !== "unreachable" ? ` ${reason.message}` : "";
      set({
        link: "down",
        loading: false,
        error: `Could not load the fleet.${detail} Check that the backend is running, then retry.`,
      });
    }
  },

  select(id) {
    set({ selectedSatelliteId: id });
  },
}));
