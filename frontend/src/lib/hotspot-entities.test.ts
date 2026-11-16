// Unit tests for the mapping from hotspots to globe markers and inspector facts.
import { describe, expect, it } from "vitest";

import { makeHotspot, makeSyntheticHotspot } from "./hotspot-factory";
import {
  formatUtc,
  hotspotFacts,
  hotspotMarker,
  hotspotsKey,
  sourceLabel,
} from "./hotspot-entities";

describe("hotspotMarker", () => {
  it("places the marker at the hotspot coordinates", () => {
    const marker = hotspotMarker(makeHotspot({ id: 4, lat: 12.5, lon: -45.25 }), null);

    expect(marker).toEqual({ id: 4, latDeg: 12.5, lonDeg: -45.25, selected: false });
  });

  it("marks only the selected hotspot", () => {
    const hotspot = makeHotspot({ id: 4 });

    expect(hotspotMarker(hotspot, 4).selected).toBe(true);
    expect(hotspotMarker(hotspot, 5).selected).toBe(false);
    expect(hotspotMarker(hotspot, null).selected).toBe(false);
  });
});

describe("hotspotsKey", () => {
  it("is unchanged by brightness or retrieval time", () => {
    const before = [makeHotspot({ id: 1 }), makeHotspot({ id: 2, lat: 5 })];
    const after = before.map((h) => ({ ...h, brightness_k: 399, retrieved_at: "2026-11-17T00:00:00Z" }));

    expect(hotspotsKey(after)).toBe(hotspotsKey(before));
  });

  it("changes when a hotspot is added or moves", () => {
    const base = [makeHotspot({ id: 1 })];

    expect(hotspotsKey([...base, makeHotspot({ id: 2 })])).not.toBe(hotspotsKey(base));
    expect(hotspotsKey([makeHotspot({ id: 1, lon: 1 })])).not.toBe(hotspotsKey(base));
  });
});

describe("sourceLabel", () => {
  it("names FIRMS hotspots NASA FIRMS", () => {
    expect(sourceLabel(makeHotspot())).toBe("NASA FIRMS");
  });

  it("names synthetic hotspots Simulated", () => {
    expect(sourceLabel(makeSyntheticHotspot())).toBe("Simulated");
  });
});

describe("formatUtc", () => {
  it("formats an ISO time as UTC to the minute", () => {
    expect(formatUtc("2026-11-16T09:42:31Z")).toBe("2026-11-16 09:42Z");
  });

  it("returns text it cannot read unchanged", () => {
    expect(formatUtc("not a date")).toBe("not a date");
  });
});

describe("hotspotFacts", () => {
  it("lists position, brightness in kelvin, confidence in percent and the times", () => {
    const facts = hotspotFacts(makeHotspot({ lat: 40.12, lon: -122.05, brightness_k: 351.24, confidence: 0.8 }));

    expect(facts).toEqual([
      { label: "Position", value: "40.12°N 122.05°W" },
      { label: "Brightness", value: "351.2 K" },
      { label: "Confidence", value: "80%" },
      { label: "Detected", value: "2026-11-15 10:00Z" },
      { label: "Retrieved", value: "2026-11-16 12:30Z" },
    ]);
  });
});
