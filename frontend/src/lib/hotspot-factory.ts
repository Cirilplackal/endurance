// Test factory for hotspots: a FIRMS fire by default, with any field overridable.
import type { Hotspot } from "@/types/hotspot";

/** Builds one hotspot; `overrides` replace any field. */
export function makeHotspot(overrides: Partial<Hotspot> = {}): Hotspot {
  return {
    id: 1,
    lat: 40.12,
    lon: -122.05,
    brightness_k: 351.2,
    confidence: 0.8,
    detected_at: "2026-11-15T10:00:00Z",
    source: "firms",
    retrieved_at: "2026-11-16T12:30:00Z",
    simulated: false,
    observed_at_min: null,
    ...overrides,
  };
}

/** Builds a synthetic (simulated) hotspot. */
export function makeSyntheticHotspot(overrides: Partial<Hotspot> = {}): Hotspot {
  return makeHotspot({ id: 100, source: "synthetic", simulated: true, ...overrides });
}
