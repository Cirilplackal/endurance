// Unit tests for the hotspot store: merging, refresh results, selection and its link to satellites.
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeHotspot, makeSyntheticHotspot } from "@/lib/hotspot-factory";
import { WATCHED_REGIONS } from "@/lib/regions";
import { useFleetStore } from "@/stores/fleet";

import { mergeHotspots, useHotspotStore } from "./hotspots";

const api = vi.hoisted(() => ({ getHotspots: vi.fn() }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...api,
}));

beforeEach(() => {
  api.getHotspots.mockReset();
  useHotspotStore.setState({ hotspots: null, selectedHotspotId: null, loading: false, error: null });
  useFleetStore.setState({ selectedSatelliteId: null });
});

describe("mergeHotspots", () => {
  it("lists the strongest first and drops repeats", () => {
    const merged = mergeHotspots([
      [makeHotspot({ id: 1, brightness_k: 340 }), makeHotspot({ id: 2, brightness_k: 367 })],
      [makeHotspot({ id: 2, brightness_k: 367 }), makeHotspot({ id: 3, brightness_k: 350 })],
    ]);

    expect(merged.map((h) => h.id)).toEqual([2, 3, 1]);
  });

  it("breaks brightness ties by confidence, then by id", () => {
    const merged = mergeHotspots([
      [
        makeHotspot({ id: 5, brightness_k: 350, confidence: 0.5 }),
        makeHotspot({ id: 4, brightness_k: 350, confidence: 0.9 }),
        makeHotspot({ id: 3, brightness_k: 350, confidence: 0.5 }),
      ],
    ]);

    expect(merged.map((h) => h.id)).toEqual([4, 3, 5]);
  });
});

describe("useHotspotStore.refresh", () => {
  it("asks for every watched region", async () => {
    api.getHotspots.mockResolvedValue({ retrieved_at: null, hotspots: [] });

    await useHotspotStore.getState().refresh();

    expect(api.getHotspots).toHaveBeenCalledTimes(WATCHED_REGIONS.length);
    expect(api.getHotspots.mock.calls.map((call) => call[0])).toEqual(
      WATCHED_REGIONS.map((r) => r.bbox),
    );
  });

  it("stores the merged hotspots", async () => {
    api.getHotspots.mockResolvedValueOnce({ retrieved_at: "t", hotspots: [makeHotspot({ id: 1 })] });
    api.getHotspots.mockResolvedValue({
      retrieved_at: "t",
      hotspots: [makeSyntheticHotspot({ id: 100, brightness_k: 380 })],
    });

    await useHotspotStore.getState().refresh();

    const state = useHotspotStore.getState();
    expect(state.hotspots?.map((h) => h.id)).toEqual([100, 1]);
    expect(state.error).toBeNull();
    expect(state.loading).toBe(false);
  });

  it("keeps the regions that answered when one fails", async () => {
    api.getHotspots.mockRejectedValueOnce(new Error("timeout"));
    api.getHotspots.mockResolvedValue({ retrieved_at: "t", hotspots: [makeHotspot({ id: 7 })] });

    await useHotspotStore.getState().refresh();

    expect(useHotspotStore.getState().hotspots?.map((h) => h.id)).toEqual([7]);
    expect(useHotspotStore.getState().error).toBeNull();
  });

  it("sets an error line and leaves the hotspots unknown when every region fails", async () => {
    api.getHotspots.mockRejectedValue(new Error("down"));

    await useHotspotStore.getState().refresh();

    const state = useHotspotStore.getState();
    expect(state.error).toContain("Could not load hotspots");
    expect(state.hotspots).toBeNull();
  });

  it("keeps the last hotspots when a later refresh fails", async () => {
    api.getHotspots.mockResolvedValue({ retrieved_at: "t", hotspots: [makeHotspot({ id: 1 })] });
    await useHotspotStore.getState().refresh();
    api.getHotspots.mockRejectedValue(new Error("down"));

    await useHotspotStore.getState().refresh();

    expect(useHotspotStore.getState().hotspots).toHaveLength(1);
    expect(useHotspotStore.getState().error).not.toBeNull();
  });

  it("clears a selection whose hotspot is gone and keeps one that remains", async () => {
    api.getHotspots.mockResolvedValue({ retrieved_at: "t", hotspots: [makeHotspot({ id: 1 })] });
    useHotspotStore.setState({ selectedHotspotId: 99 });
    await useHotspotStore.getState().refresh();
    expect(useHotspotStore.getState().selectedHotspotId).toBeNull();

    useHotspotStore.setState({ selectedHotspotId: 1 });
    await useHotspotStore.getState().refresh();
    expect(useHotspotStore.getState().selectedHotspotId).toBe(1);
  });
});

describe("selection", () => {
  it("selecting a hotspot deselects the satellite", () => {
    useFleetStore.setState({ selectedSatelliteId: 2 });

    useHotspotStore.getState().select(5);

    expect(useHotspotStore.getState().selectedHotspotId).toBe(5);
    expect(useFleetStore.getState().selectedSatelliteId).toBeNull();
  });

  it("selecting a satellite deselects the hotspot", () => {
    useHotspotStore.setState({ selectedHotspotId: 5 });

    useFleetStore.getState().select(2);

    expect(useFleetStore.getState().selectedSatelliteId).toBe(2);
    expect(useHotspotStore.getState().selectedHotspotId).toBeNull();
  });

  it("clearing the hotspot selection leaves the satellite alone", () => {
    useFleetStore.setState({ selectedSatelliteId: 3 });

    useHotspotStore.getState().select(null);

    expect(useFleetStore.getState().selectedSatelliteId).toBe(3);
  });

  it("clearing the satellite selection leaves the hotspot alone", () => {
    useHotspotStore.setState({ selectedHotspotId: 5 });

    useFleetStore.getState().select(null);

    expect(useHotspotStore.getState().selectedHotspotId).toBe(5);
  });
});
