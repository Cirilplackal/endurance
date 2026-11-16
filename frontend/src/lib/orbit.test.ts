// Parity test: the TypeScript orbit formula must match data/fixtures/orbit_parity.json from the backend.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { orbitRing, orbitTrack, position, wrapLongitudeDeg } from "./orbit";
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

describe("orbitRing", () => {
  const sat = fixture.satellites[2];

  it("returns steps + 1 points that start and end at the satellite position", () => {
    const ring = orbitRing(sat, 40, 120);
    const here = position(sat, 40);

    expect(ring).toHaveLength(121);
    expect(ring[0].latDeg).toBeCloseTo(here.latDeg, 9);
    expect(ring[0].lonDeg).toBeCloseTo(here.lonDeg, 9);
    expect(ring[120].latDeg).toBeCloseTo(here.latDeg, 6);
    expect(Math.abs(ring[120].lonDeg - here.lonDeg) % 360).toBeCloseTo(0, 6);
  });

  it("peaks at the inclination in latitude", () => {
    const maxLat = Math.max(...orbitRing(sat, 0, 360).map((p) => p.latDeg));

    expect(maxLat).toBeCloseTo(sat.inclination_deg, 1);
  });

  it("keeps the same ring when the satellite moves along it", () => {
    // Same sim time for the Earth, different phase along the orbit: same ring, different start.
    const a = orbitRing({ ...sat, phase_rad: 0 }, 0, 120);
    const b = orbitRing({ ...sat, phase_rad: (2 * Math.PI) / 120 }, 0, 120);

    expect(b[0].latDeg).toBeCloseTo(a[1].latDeg, 9);
    expect(b[0].lonDeg).toBeCloseTo(a[1].lonDeg, 9);
  });

  it("rejects a non-positive step count", () => {
    expect(() => orbitRing(sat, 0, 0)).toThrow(RangeError);
  });
});
