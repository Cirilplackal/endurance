// Unit tests for the footprint circle drawn under a satellite.
import { describe, expect, it } from "vitest";

import { footprintRadiusM, footprintRing, footprintRotation } from "./footprint";

const RAD = Math.PI / 180;

/** Great-circle angle between two points, in degrees. */
function arcDeg(latA: number, lonA: number, latB: number, lonB: number): number {
  const cos =
    Math.sin(latA * RAD) * Math.sin(latB * RAD) +
    Math.cos(latA * RAD) * Math.cos(latB * RAD) * Math.cos((lonA - lonB) * RAD);
  return Math.acos(Math.min(1, Math.max(-1, cos))) / RAD;
}

describe("footprintRing", () => {
  it("is closed, with one more pair than segments", () => {
    const ring = footprintRing(10, 20, 8, 16);

    expect(ring).toHaveLength(17);
    expect(ring[0]).toEqual(ring[16]);
  });

  it("keeps every point at the footprint radius from the centre", () => {
    for (const [lat, lon] of [
      [0, 0],
      [42.4, -121.75],
      [-60, 170],
      [78, 15],
    ]) {
      for (const [pointLon, pointLat] of footprintRing(lat, lon, 8, 32)) {
        expect(arcDeg(lat, lon, pointLat, pointLon)).toBeCloseTo(8, 6);
      }
    }
  });

  it("reaches north of the centre by the radius at bearing zero", () => {
    const [lon, lat] = footprintRing(10, 20, 8, 8)[0];

    expect(lat).toBeCloseTo(18, 6);
    expect(lon).toBeCloseTo(20, 6);
  });

  it("wraps longitudes across the antimeridian into [-180, 180)", () => {
    const longitudes = footprintRing(0, 179, 8, 16).map(([lon]) => lon);

    expect(longitudes.every((lon) => lon >= -180 && lon < 180)).toBe(true);
    expect(longitudes.some((lon) => lon < -170)).toBe(true);
  });

  it("rejects too few segments", () => {
    expect(() => footprintRing(0, 0, 8, 2)).toThrow(RangeError);
    expect(() => footprintRing(0, 0, 8, 4.5)).toThrow(RangeError);
  });
});

describe("footprintRadiusM", () => {
  it("is the length of the arc on the ground", () => {
    // 8 degrees of arc on a sphere of radius 6371 km is about 890 km.
    expect(footprintRadiusM(8) / 1000).toBeCloseTo(889.5, 0);
    expect(footprintRadiusM(0)).toBe(0);
  });
});

describe("footprintRotation", () => {
  /** Turns the vector `v` by the row-major matrix `m`. */
  const turn = (m: number[], v: number[]) => [
    m[0] * v[0] + m[1] * v[1] + m[2] * v[2],
    m[3] * v[0] + m[4] * v[1] + m[5] * v[2],
    m[6] * v[0] + m[7] * v[1] + m[8] * v[2],
  ];

  it.each([
    [0, 0],
    [42.4, -121.75],
    [-36.5, -34.9],
    [78, 170],
    [-89, 15],
  ])("turns the point at (0, 0) into the point at (%f, %f)", (lat, lon) => {
    const [x, y, z] = turn(footprintRotation(lat, lon), [1, 0, 0]);

    expect(x).toBeCloseTo(Math.cos(lat * RAD) * Math.cos(lon * RAD), 9);
    expect(y).toBeCloseTo(Math.cos(lat * RAD) * Math.sin(lon * RAD), 9);
    expect(z).toBeCloseTo(Math.sin(lat * RAD), 9);
  });

  it("is a rotation: it keeps lengths and has determinant 1", () => {
    const m = footprintRotation(33, 77);
    const [x, y, z] = turn(m, [0.3, -0.5, 0.8]);
    const det =
      m[0] * (m[4] * m[8] - m[5] * m[7]) -
      m[1] * (m[3] * m[8] - m[5] * m[6]) +
      m[2] * (m[3] * m[7] - m[4] * m[6]);

    expect(Math.hypot(x, y, z)).toBeCloseTo(Math.hypot(0.3, -0.5, 0.8), 9);
    expect(det).toBeCloseTo(1, 9);
  });
});
