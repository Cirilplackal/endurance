// Types for GET /hotspots, matching docs/contracts.md, sections 4 and 6.

/** Where a hotspot came from: NASA FIRMS (real) or the synthetic fallback. */
export type HotspotSource = "firms" | "synthetic";

/** One detected fire. Angles in degrees, brightness in kelvin. */
export interface Hotspot {
  id: number;
  lat: number;
  lon: number;
  brightness_k: number;
  // 0 (unlikely a fire) to 1 (certain).
  confidence: number;
  // UTC, ISO 8601.
  detected_at: string;
  source: HotspotSource;
  retrieved_at: string;
  simulated: boolean;
  // Sim minute of the earliest stored capture of this fire, from any mission; null if none.
  observed_at_min: number | null;
}

/** Response of GET /hotspots. */
export interface HotspotsResponse {
  retrieved_at: string | null;
  hotspots: Hotspot[];
}

/** A bounding box as [west, south, east, north], in degrees. */
export type Bbox = [number, number, number, number];
