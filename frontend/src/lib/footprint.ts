// The ground footprint of a satellite sensor: a circle of fixed angular radius around the point below it.
import { wrapLongitudeDeg } from "@/lib/orbit";

const RAD_PER_DEG = Math.PI / 180;

/**
 * Returns a closed ring of `[lon, lat]` pairs, in degrees, on a circle of angular radius
 * `radiusDeg` (degrees of arc on the sphere) around the ground point (`latDeg`, `lonDeg`).
 * The first and last pairs are equal. `steps` is the number of segments, at least 3.
 */
export function footprintRing(
  latDeg: number,
  lonDeg: number,
  radiusDeg: number,
  steps: number,
): [number, number][] {
  if (!Number.isInteger(steps) || steps < 3) {
    throw new RangeError("steps must be an integer of at least 3");
  }
  const lat = latDeg * RAD_PER_DEG;
  const arc = radiusDeg * RAD_PER_DEG;
  const ring: [number, number][] = [];
  for (let i = 0; i <= steps; i += 1) {
    // Walk `arc` radians from the centre along each bearing (spherical destination point).
    const bearing = (2 * Math.PI * (i % steps)) / steps;
    const pointLat = Math.asin(
      Math.sin(lat) * Math.cos(arc) + Math.cos(lat) * Math.sin(arc) * Math.cos(bearing),
    );
    const eastRad = Math.atan2(
      Math.sin(bearing) * Math.sin(arc) * Math.cos(lat),
      Math.cos(arc) - Math.sin(lat) * Math.sin(pointLat),
    );
    ring.push([wrapLongitudeDeg(lonDeg + eastRad / RAD_PER_DEG), pointLat / RAD_PER_DEG]);
  }
  return ring;
}

/** Mean Earth radius, in metres, used to turn an angular footprint radius into a ground distance. */
const EARTH_RADIUS_M = 6_371_008.8;

/** Returns the ground distance, in metres, of `radiusDeg` degrees of arc. */
export function footprintRadiusM(radiusDeg: number): number {
  return radiusDeg * RAD_PER_DEG * EARTH_RADIUS_M;
}

/**
 * Returns the 3x3 rotation, row by row, that turns the point at latitude 0, longitude 0 into the
 * point at (`latDeg`, `lonDeg`). A circle drawn once at (0, 0) and turned by this matrix lies
 * on the ground under the satellite, so moving a footprint costs one matrix per frame instead of
 * a new mesh.
 */
export function footprintRotation(latDeg: number, lonDeg: number): number[] {
  const lat = latDeg * RAD_PER_DEG;
  const lon = lonDeg * RAD_PER_DEG;
  const [cLat, sLat, cLon, sLon] = [Math.cos(lat), Math.sin(lat), Math.cos(lon), Math.sin(lon)];
  // Turn about Y by -lat, then about Z by lon.
  return [cLon * cLat, -sLon, -cLon * sLat, sLon * cLat, cLon, -sLon * sLat, sLat, 0, cLat];
}
