// Parity test: the TypeScript orbit formula must match data/fixtures/orbit_parity.json from the backend.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { orbitTrack, position, wrapLongitudeDeg } from "./orbit";
import { EARTH_ROTATION_DEG_PER_MIN, SIM_EPOCH } from "./sim-constants";
import type { OrbitElements } from "@/types/fleet";

interface Fixture {
  constants: { earth_rotation_deg_per_min: number; sim_epoch: string };
  satellites: (OrbitElements & { id: number })[];
  entries: { t_min: number; positions: { id: number; lat_deg: number; lon_deg: number }[] }[];
}

const fixture: Fixture = JSON.parse(
  readFileSync(resolve(__dirname, "../../../data/fixtures/orbit_parity.json"), "utf-8"),
);
// Tolerance in degrees, same as the backend test.
const TOLERANCE_DEG = 0.01;

describe("position", () => {
  it("matches every backend fixture entry within 0.01 degrees", () => {
    for (const entry of fixture.entries) {
      for (const expected of entry.positions) {
        const sat = fixture.satellites.find((s) => s.id === expected.id)!;
        const actual = position(sat, entry.t_min);
        expect(Math.abs(actual.latDeg - expected.lat_deg)).toBeLessThan(TOLERANCE_DEG);
        expect(Math.abs(actual.lonDeg - expected.lon_deg)).toBeLessThan(TOLERANCE_DEG);
      }
    }
  });

  it("keeps longitude in [-180, 180) across a full day, including the wrap", () => {
    const sat = fixture.satellites[0];
    let wraps = 0;
    let previous = position(sat, 0).lonDeg;
    for (let t = 0.25; t <= 1440; t += 0.25) {
      const lon = position(sat, t).lonDeg;
      expect(lon).toBeGreaterThanOrEqual(-180);
      expect(lon).toBeLessThan(180);
      // A jump of more than half a turn can only be the wrap, not real motion.
      if (Math.abs(lon - previous) > 180) wraps += 1;
      previous = lon;
    }
    expect(wraps).toBeGreaterThan(0);
  });
});

describe("wrapLongitudeDeg", () => {
  it("wraps values on both sides of the range", () => {
    expect(wrapLongitudeDeg(190)).toBeCloseTo(-170);
    expect(wrapLongitudeDeg(-190)).toBeCloseTo(170);
    expect(wrapLongitudeDeg(180)).toBe(-180);
    expect(wrapLongitudeDeg(-180)).toBe(-180);
  });
});

describe("sim constants", () => {
  it("equal the values stored in the backend fixture", () => {
    expect(EARTH_ROTATION_DEG_PER_MIN).toBe(fixture.constants.earth_rotation_deg_per_min);
    expect(SIM_EPOCH).toBe(fixture.constants.sim_epoch);
  });
});

describe("orbitTrack", () => {
  const sat = fixture.satellites[1];

  it("returns steps + 1 points", () => {
    expect(orbitTrack(sat, 12, 90)).toHaveLength(91);
  });

  it("starts at the satellite's current position", () => {
    expect(orbitTrack(sat, 12, 90)[0]).toEqual(position(sat, 12));
  });

  it("rejects a non-positive step count", () => {
    expect(() => orbitTrack(sat, 0, 0)).toThrow(RangeError);
  });
});
