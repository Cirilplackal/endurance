// What the capture table and inspector show for an observation: readings with units, confidence, size.
import type { SensorType } from "@/types/fleet";
import type { Observation } from "@/types/mission";

/** One labelled value of a reading, for the inspector. */
export interface ReadingFact {
  label: string;
  value: string;
}

/** Shown where a reading does not have the value its sensor should give. */
const MISSING = "–";

/** Returns `value` with one decimal and `unit`, or a dash if it is not a number. */
function measure(value: number | boolean | undefined, unit: string): string {
  return typeof value === "number" ? `${value.toFixed(1)} ${unit}` : MISSING;
}

/** Returns whole degrees, or a dash if it is not a number. */
function degrees(value: number | boolean | undefined): string {
  return typeof value === "number" ? `${Math.round(value)}°` : MISSING;
}

/** Returns a whole percent, or a dash if it is not a number. */
function percent(value: number | boolean | undefined): string {
  return typeof value === "number" ? `${Math.round(value)}%` : MISSING;
}

/**
 * Returns the labelled values of a reading, each with its unit: thermal brightness in kelvin,
 * optical smoke and resolution in metres, radar burn area in square kilometres, weather cloud
 * cover in percent and wind in kilometres per hour with its direction in degrees.
 */
export function readingFacts(sensor: SensorType, reading: Observation["reading"]): ReadingFact[] {
  switch (sensor) {
    case "thermal":
      return [{ label: "Brightness", value: measure(reading.brightness_k, "K") }];
    case "optical":
      return [
        {
          label: "Smoke",
          value:
            typeof reading.smoke_visible === "boolean"
              ? reading.smoke_visible
                ? "Visible"
                : "Not visible"
              : MISSING,
        },
        { label: "Resolution", value: measure(reading.resolution_m, "m") },
      ];
    case "radar":
      return [{ label: "Burn area", value: measure(reading.burn_area_km2, "km²") }];
    case "weather":
      return [
        { label: "Cloud cover", value: percent(reading.cloud_cover_pct) },
        { label: "Wind speed", value: measure(reading.wind_kph, "km/h") },
        { label: "Wind direction", value: degrees(reading.wind_dir_deg) },
      ];
  }
}

/** Returns a reading as one line for a table cell, for example `351.2 K` or `40% cloud · 22.0 km/h`. */
export function formatReading(sensor: SensorType, reading: Observation["reading"]): string {
  const facts = readingFacts(sensor, reading);
  switch (sensor) {
    case "thermal":
    case "radar":
      return facts[0].value;
    case "optical":
      return `${facts[0].value === "Visible" ? "Smoke visible" : facts[0].value === "Not visible" ? "No smoke" : MISSING} · ${facts[1].value}`;
    case "weather":
      return `${facts[0].value} cloud · ${facts[1].value} · ${facts[2].value}`;
  }
}

/** Returns a confidence in [0, 1] as a whole percent, for example `39%`. */
export function formatConfidence(confidence: number): string {
  return `${Math.round(confidence * 100)}%`;
}

/** Returns a data size in megabytes, for example `40.0 MB`. */
export function formatDataSize(megabytes: number): string {
  return `${megabytes.toFixed(1)} MB`;
}
