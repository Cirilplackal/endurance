// Test factory for fleet data: the four seed satellites with fixed values.
import type { FleetResponse, FleetSatellite } from "@/types/fleet";

/** Builds one satellite; `overrides` replace any field. */
export function makeSatellite(overrides: Partial<FleetSatellite> = {}): FleetSatellite {
  return {
    id: 1,
    name: "ORION",
    callsign: "ORN-01",
    capability: "Optical imaging",
    sensor_type: "optical",
    inclination_deg: 65,
    raan_deg: 0,
    period_min: 95,
    phase_rad: 0,
    altitude_km: 526,
    footprint_radius_deg: 8,
    status: "available",
    battery_pct: 100,
    storage_pct: 0,
    updated_at: "2026-01-01T00:00:00Z",
    simulated: true,
    position: { lat_deg: 0, lon_deg: 0 },
    ...overrides,
  };
}

/** The four seed satellites at sim time 0. */
export function makeFleet(): FleetResponse {
  return {
    sim_time_min: 0,
    simulated: true,
    satellites: [
      makeSatellite(),
      makeSatellite({ id: 2, name: "TARS", callsign: "TRS-02", sensor_type: "radar", inclination_deg: 72, period_min: 98 }),
      makeSatellite({ id: 3, name: "PEGASUS", callsign: "PGS-03", sensor_type: "thermal", inclination_deg: 60, period_min: 92 }),
      makeSatellite({ id: 4, name: "OBLIVION", callsign: "OBL-04", sensor_type: "weather", inclination_deg: 78, period_min: 101 }),
    ],
  };
}
