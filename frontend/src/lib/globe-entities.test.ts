// Unit tests for the mapping from fleet data to globe entities.
import { describe, expect, it } from "vitest";

import { makeFleet, makeSatellite } from "./fleet-factory";
import { fleetShapeKey, formatLatLon, ORBIT_LINE_STEPS, orbitLine, satelliteMarker } from "./globe-entities";
import { position } from "./orbit";

describe("formatLatLon", () => {
  it.each([
    [12.345, 45.678, "12.35°N 45.68°E"],
    [-0.5, -179.999, "0.50°S 180.00°W"],
  ])("formats %s, %s", (lat, lon, expected) => {
    expect(formatLatLon(lat, lon)).toBe(expected);
  });
});

describe("satelliteMarker", () => {
  const sat = makeSatellite({ inclination_deg: 65, period_min: 95, altitude_km: 526 });

  it("uses the orbit formula for the position", () => {
    const marker = satelliteMarker(sat, 17, false);
    const expected = position(sat, 17);

    expect(marker.latDeg).toBe(expected.latDeg);
    expect(marker.lonDeg).toBe(expected.lonDeg);
  });

  it("places the marker at the satellite altitude in metres", () => {
    expect(satelliteMarker(sat, 0, false).altitudeM).toBe(526_000);
  });

  it("labels an unselected satellite with its callsign only", () => {
    expect(satelliteMarker(sat, 0, false).label).toBe("ORN-01");
  });

  it("adds latitude and longitude to the label when selected", () => {
    const marker = satelliteMarker(sat, 17, true);

    expect(marker.label).toBe(`ORN-01\n${formatLatLon(marker.latDeg, marker.lonDeg)}`);
    expect(marker.selected).toBe(true);
  });

  it("maps every satellite of the fleet to its own marker", () => {
    const callsigns = makeFleet().satellites.map((s) => satelliteMarker(s, 0, false).label);

    expect(callsigns).toEqual(["ORN-01", "TRS-02", "PGS-03", "OBL-04"]);
  });
});

describe("orbitLine", () => {
  it("is a closed ring at the satellite altitude that starts at the satellite", () => {
    const sat = makeSatellite({ altitude_km: 670 });

    const line = orbitLine(sat, 30);

    expect(line).toHaveLength(ORBIT_LINE_STEPS + 1);
    expect(line.every((p) => p.altitudeM === 670_000)).toBe(true);
    expect(line[0].latDeg).toBe(position(sat, 30).latDeg);
    expect(line[0].lonDeg).toBe(position(sat, 30).lonDeg);
    expect(line[ORBIT_LINE_STEPS].latDeg).toBeCloseTo(line[0].latDeg, 6);
  });
});

describe("fleetShapeKey", () => {
  it("ignores battery, storage and status changes", () => {
    const before = makeFleet().satellites;
    const after = before.map((s) => ({ ...s, battery_pct: 12, status: "tasked" as const }));

    expect(fleetShapeKey(after)).toBe(fleetShapeKey(before));
  });

  it("changes when an orbital element changes", () => {
    const before = makeFleet().satellites;
    const after = before.map((s, i) => (i === 0 ? { ...s, period_min: 96 } : s));

    expect(fleetShapeKey(after)).not.toBe(fleetShapeKey(before));
  });
});
