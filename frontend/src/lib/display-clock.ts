// Display sim time for the globe until the sim clock controls (E2.4) take over.

/** Simulated minutes that pass per real second on the globe. */
export const SIM_MIN_PER_REAL_S = 5;

/** Returns the display sim time in minutes, `elapsedMs` real milliseconds after `anchorMin`. */
export function displaySimTimeMin(anchorMin: number, elapsedMs: number): number {
  return anchorMin + (elapsedMs / 1000) * SIM_MIN_PER_REAL_S;
}
