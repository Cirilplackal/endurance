// Maps hotspots to what the globe draws, and to the facts the inspector shows.
import { formatLatLon } from "@/lib/globe-entities";
import type { Hotspot } from "@/types/hotspot";

/** Where and how to draw one hotspot. Angles in degrees. */
export interface HotspotMarker {
  id: number;
  latDeg: number;
  lonDeg: number;
  selected: boolean;
}

/** Returns the marker for `hotspot`; hotspots sit on the ground, so there is no altitude. */
export function hotspotMarker(hotspot: Hotspot, selectedId: number | null): HotspotMarker {
  return {
    id: hotspot.id,
    latDeg: hotspot.lat,
    lonDeg: hotspot.lon,
    selected: hotspot.id === selectedId,
  };
}

/** Returns a key that changes only when a hotspot is added, removed or moved. */
export function hotspotsKey(hotspots: readonly Hotspot[]): string {
  return hotspots.map((h) => `${h.id}:${h.lat}:${h.lon}`).join("|");
}

/** Returns the name shown for a hotspot's source: "NASA FIRMS" or "Simulated". */
export function sourceLabel(hotspot: Hotspot): string {
  return hotspot.source === "firms" ? "NASA FIRMS" : "Simulated";
}

/** Formats an ISO 8601 UTC time as `2026-11-16 09:42Z`. */
export function formatUtc(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const text = date.toISOString();
  return `${text.slice(0, 10)} ${text.slice(11, 16)}Z`;
}

/** Returns the label rows for the inspector: name and mono value. */
export function hotspotFacts(hotspot: Hotspot): { label: string; value: string }[] {
  return [
    { label: "Position", value: formatLatLon(hotspot.lat, hotspot.lon) },
    { label: "Brightness", value: `${hotspot.brightness_k.toFixed(1)} K` },
    { label: "Confidence", value: `${Math.round(hotspot.confidence * 100)}%` },
    { label: "Detected", value: formatUtc(hotspot.detected_at) },
    { label: "Retrieved", value: formatUtc(hotspot.retrieved_at) },
  ];
}
