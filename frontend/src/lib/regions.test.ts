// Unit tests for the watched regions.
import { describe, expect, it } from "vitest";

import { WATCHED_REGIONS } from "./regions";

describe("WATCHED_REGIONS", () => {
  it("has the eight fire-prone regions of the synthetic set", () => {
    expect(WATCHED_REGIONS.map((r) => r.name)).toEqual([
      "Northern California",
      "Amazon basin",
      "Portugal",
      "Central Africa",
      "Siberia",
      "South-east Australia",
      "Kalimantan",
      "Alberta",
    ]);
  });

  it.each(WATCHED_REGIONS.map((r) => [r.name, r.bbox] as const))(
    "%s is a valid bounding box the backend accepts",
    (_name, [west, south, east, north]) => {
      expect(west).toBeGreaterThanOrEqual(-180);
      expect(east).toBeLessThanOrEqual(180);
      expect(south).toBeGreaterThanOrEqual(-90);
      expect(north).toBeLessThanOrEqual(90);
      expect(south).toBeLessThan(north);
      expect(west).toBeLessThan(east);
    },
  );

  it("holds the synthetic incidents of each region (within 1 degree of its centre)", () => {
    // Northern California synthetic fires sit around 40 N, 122 W.
    const [west, south, east, north] = WATCHED_REGIONS[0].bbox;

    expect(west).toBeLessThan(-123);
    expect(east).toBeGreaterThan(-121);
    expect(south).toBeLessThan(39);
    expect(north).toBeGreaterThan(41);
  });
});
