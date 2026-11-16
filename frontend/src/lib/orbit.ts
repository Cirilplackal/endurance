// Circular-orbit position formula, a port of backend/app/simulation/engine.py (docs/contracts.md, section 1).

import { EARTH_ROTATION_DEG_PER_MIN } from "@/lib/sim-constants";
import type { OrbitElements } from "@/types/fleet";

/** Ground point below a satellite, in degrees. */
export interface GroundPoint {
  latDeg: number;
  lonDeg: number;
}

const RAD_PER_DEG = Math.PI / 180;

/** Wraps a longitude in degrees into [-180, 180). */
export function wrapLongitudeDeg(lonDeg: number): number {
  // JavaScript's % keeps the sign of the dividend, so shift twice to stay positive.
  return ((((lonDeg + 180) % 360) + 360) % 360) - 180;
}

/** Ground point under an orbit angle `alongRad` (radians), with the Earth turned `earthDeg` (degrees) east. */
function groundPoint(sat: OrbitElements, alongRad: number, earthDeg: number): GroundPoint {
  const inclinationRad = sat.inclination_deg * RAD_PER_DEG;

  // 1. Tilt the orbit plane by the inclination: latitude peaks at the inclination.
  const latRad = Math.asin(Math.sin(inclinationRad) * Math.sin(alongRad));
  const nodeOffsetRad = Math.atan2(Math.cos(inclinationRad) * Math.sin(alongRad), Math.cos(alongRad));

  // 2. The Earth turns east under the orbit, so the ground track drifts west.
  const lonDeg = sat.raan_deg + nodeOffsetRad / RAD_PER_DEG - earthDeg;
  return { latDeg: latRad / RAD_PER_DEG, lonDeg: wrapLongitudeDeg(lonDeg) };
}

/** Returns the point directly below `sat` at sim time `tMin` (minutes). */
export function position(sat: OrbitElements, tMin: number): GroundPoint {
  const alongRad = sat.phase_rad + (2 * Math.PI * tMin) / sat.period_min;
  return groundPoint(sat, alongRad, EARTH_ROTATION_DEG_PER_MIN * tMin);
}

/** Returns `steps + 1` points of one full orbit starting at `tMin` (minutes), first equal to `position`. */
export function orbitTrack(sat: OrbitElements, tMin: number, steps: number): GroundPoint[] {
  if (!Number.isInteger(steps) || steps < 1) {
    throw new RangeError("steps must be a positive integer");
  }
  return Array.from({ length: steps + 1 }, (_, i) => position(sat, tMin + (i * sat.period_min) / steps));
}

/**
 * Returns `steps + 1` points of the closed orbit through the satellite at `tMin` (minutes), with
 * the Earth held still at that time. The first and last points equal `position`. Unlike
 * `orbitTrack`, the ring does not run ahead of the satellite, so it reads as a fixed orbit.
 */
export function orbitRing(sat: OrbitElements, tMin: number, steps: number): GroundPoint[] {
  if (!Number.isInteger(steps) || steps < 1) {
    throw new RangeError("steps must be a positive integer");
  }
  const alongNowRad = sat.phase_rad + (2 * Math.PI * tMin) / sat.period_min;
  const earthDeg = EARTH_ROTATION_DEG_PER_MIN * tMin;
  return Array.from({ length: steps + 1 }, (_, i) =>
    groundPoint(sat, alongNowRad + (2 * Math.PI * i) / steps, earthDeg),
  );
}
