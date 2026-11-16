// Hotspot store: the fires shown on the globe, refreshed from the API, and the selected one.
import { create } from "zustand";

import { getHotspots } from "@/lib/api";
import { WATCHED_REGIONS } from "@/lib/regions";
import { useFleetStore } from "@/stores/fleet";
import type { Hotspot } from "@/types/hotspot";

interface HotspotState {
  // Null until the first successful refresh.
  hotspots: Hotspot[] | null;
  selectedHotspotId: number | null;
  loading: boolean;
  // One line for the operator; null when the last refresh worked.
  error: string | null;
  refresh: () => Promise<void>;
  select: (id: number | null) => void;
}

/** Merges per-region answers into one list, strongest first, without repeats. */
export function mergeHotspots(answers: Hotspot[][]): Hotspot[] {
  const byId = new Map<number, Hotspot>();
  for (const answer of answers) for (const hotspot of answer) byId.set(hotspot.id, hotspot);
  return [...byId.values()].sort(
    (a, b) => b.brightness_k - a.brightness_k || b.confidence - a.confidence || a.id - b.id,
  );
}

/** Zustand store for hotspots. `useHotspotPolling` refreshes it every 60 seconds. */
export const useHotspotStore = create<HotspotState>((set, get) => ({
  hotspots: null,
  selectedHotspotId: null,
  loading: false,
  error: null,

  async refresh() {
    set({ loading: true });
    // Regions are asked for in parallel; one failing region does not hide the others.
    const answers = await Promise.allSettled(WATCHED_REGIONS.map((region) => getHotspots(region.bbox)));
    const worked = answers.flatMap((a) => (a.status === "fulfilled" ? [a.value.hotspots] : []));
    if (worked.length === 0) {
      set({ loading: false, error: "Could not load hotspots. Check that the backend is running." });
      return;
    }
    const hotspots = mergeHotspots(worked);
    const selected = get().selectedHotspotId;
    set({
      hotspots,
      loading: false,
      error: null,
      selectedHotspotId: hotspots.some((h) => h.id === selected) ? selected : null,
    });
  },

  select(id) {
    set({ selectedHotspotId: id });
    // The inspector shows one thing at a time, so choosing a hotspot clears the satellite.
    if (id !== null) useFleetStore.getState().select(null);
  },
}));

// Choosing a satellite clears the selected hotspot.
useFleetStore.subscribe((state, previous) => {
  if (state.selectedSatelliteId !== null && state.selectedSatelliteId !== previous.selectedSatelliteId) {
    useHotspotStore.setState({ selectedHotspotId: null });
  }
});
