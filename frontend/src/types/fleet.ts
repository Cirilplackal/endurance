// Types for GET /fleet, matching docs/contracts.md, sections 3, 4 and 6.

/** Sensor carried by a satellite. */
export type SensorType = "optical" | "radar" | "thermal" | "weather";

/** Whether a satellite can accept a new assignment. */
export type SatelliteStatus = "available" | "tasked" | "offline";

/** Point on the ground below a satellite: latitude in [-90, 90], longitude in [-180, 180), degrees. */
export interface Position {
  lat_deg: number;
  lon_deg: number;
}

/** Circular-orbit elements, the only fields the orbit formula needs. */
export interface OrbitElements {
  inclination_deg: number;
  raan_deg: number;
  period_min: number;
  // Angle along the orbit from the ascending node at sim time 0, radians.
  phase_rad: number;
}

/** One satellite as returned by the API, with its simulated position. */
export interface FleetSatellite extends OrbitElements {
  id: number;
  name: string;
  callsign: string;
  capability: string;
  sensor_type: SensorType;
  altitude_km: number;
  // Angular radius of the sensor footprint on the ground, degrees.
  footprint_radius_deg: number;
  status: SatelliteStatus;
  // Percent, 0-100.
  battery_pct: number;
  storage_pct: number;
  updated_at: string;
  simulated: true;
  position: Position;
}

/** The whole fleet at one sim time (minutes since the sim epoch). */
export interface FleetResponse {
  sim_time_min: number;
  simulated: true;
  satellites: FleetSatellite[];
}

/** Response of GET /health: whether the database, Ollama and the MCP server answer. */
export interface HealthResponse {
  db: "ok" | "down";
  ollama: "ok" | "down";
  mcp: "ok" | "down";
}

/** Response of GET /sim/clock: lets a client follow the backend sim clock without polling. */
export interface SimClockResponse {
  // Sim minutes since `epoch` when the response was made.
  sim_time_min: number;
  // Simulated minutes per real second.
  speed: number;
  epoch: string;
  simulated: true;
}
