// Maps fleet data at a sim time to what the globe draws: marker position, label and orbit line.
import { orbitTrack, position } from "@/lib/orbit";
import type { FleetSatellite } from "@/types/fleet";

/** Points in one orbit line; 120 steps is about 3 degrees of orbit each. */
export const ORBIT_LINE_STEPS = 120;

/** Where and how to draw one satellite. Angles in degrees, altitude in metres. */
export interface SatelliteMarker {
  id: number;
  latDeg: number;
  lonDeg: number;
  altitudeM: number;
  selected: boolean;
  // Callsign, plus a second line with the position when selected.
  label: string;
}

/** A point of an orbit line. Angles in degrees, altitude in metres. */
export interface OrbitLinePoint {
  latDeg: number;
  lonDeg: number;
  altitudeM: number;
}

/** Formats a position as `12.34°N 45.67°E`. */
export function formatLatLon(latDeg: number, lonDeg: number): string {
  const ns = latDeg >= 0 ? "N" : "S";
  const ew = lonDeg >= 0 ? "E" : "W";
  return `${Math.abs(latDeg).toFixed(2)}°${ns} ${Math.abs(lonDeg).toFixed(2)}°${ew}`;
}

/** Returns the marker for `sat` at sim time `tMin` (minutes), computed from its orbital elements. */
export function satelliteMarker(sat: FleetSatellite, tMin: number, selected: boolean): SatelliteMarker {
  const { latDeg, lonDeg } = position(sat, tMin);
  return {
    id: sat.id,
    latDeg,
    lonDeg,
    altitudeM: sat.altitude_km * 1000,
    selected,
    label: selected ? `${sat.callsign}\n${formatLatLon(latDeg, lonDeg)}` : sat.callsign,
  };
}

/** Returns the orbit line of `sat` from sim time `tMin` (minutes) for one orbit, at its altitude. */
export function orbitLine(sat: FleetSatellite, tMin: number): OrbitLinePoint[] {
  const altitudeM = sat.altitude_km * 1000;
  return orbitTrack(sat, tMin, ORBIT_LINE_STEPS).map(({ latDeg, lonDeg }) => ({
    latDeg,
    lonDeg,
    altitudeM,
  }));
}

/** Returns a key that changes only when a satellite is added, removed or its orbit changes. */
export function fleetShapeKey(satellites: readonly FleetSatellite[]): string {
  return satellites
    .map((s) => [s.id, s.callsign, s.altitude_km, s.inclination_deg, s.raan_deg, s.period_min, s.phase_rad].join(":"))
    .join("|");
}
