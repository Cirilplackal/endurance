// The fire-prone regions the globe watches. Each one is asked for separately, so the map shows
// fires spread across the world instead of 200 arbitrary ones from a single worldwide request.
import type { Bbox } from "@/types/hotspot";

/** A named region and its bounding box as [west, south, east, north], in degrees. */
export interface WatchedRegion {
  name: string;
  bbox: Bbox;
}

/** Half-height and half-width of each box around its centre, in degrees. */
const HALF_LAT_DEG = 6;
const HALF_LON_DEG = 8;

function around(name: string, latDeg: number, lonDeg: number): WatchedRegion {
  return {
    name,
    bbox: [lonDeg - HALF_LON_DEG, latDeg - HALF_LAT_DEG, lonDeg + HALF_LON_DEG, latDeg + HALF_LAT_DEG],
  };
}

/** The eight regions of the synthetic incident set, centred where its incidents are. */
export const WATCHED_REGIONS: readonly WatchedRegion[] = [
  around("Northern California", 40.0, -122.0),
  around("Amazon basin", -8.0, -60.0),
  around("Portugal", 40.2, -8.0),
  around("Central Africa", 4.0, 22.0),
  around("Siberia", 58.0, 105.0),
  around("South-east Australia", -37.0, 147.0),
  around("Kalimantan", -2.0, 114.0),
  around("Alberta", 55.0, -115.0),
];
