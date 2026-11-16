// Formats sim time for the top bar.
import { SIM_EPOCH } from "@/lib/sim-constants";

const EPOCH_MS = Date.parse(SIM_EPOCH);

/** Returns `SIM yyyy-mm-dd hh:mm:ssZ` for sim time `tMin` (minutes since the sim epoch). */
export function formatSimTime(tMin: number): string {
  const iso = new Date(EPOCH_MS + tMin * 60_000).toISOString();
  return `SIM ${iso.slice(0, 10)} ${iso.slice(11, 19)}Z`;
}
