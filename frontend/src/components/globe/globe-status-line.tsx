// The count line on the globe: how many assets and hotspots are shown, or a dash if unknown.
"use client";

import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";

/** Returns the count line text, for example `4 assets · 56 hotspots`; unknown counts read `–`. */
export function countLine(assets: number | null, hotspots: number | null): string {
  return `${assets ?? "–"} assets · ${hotspots ?? "–"} hotspots`;
}

/** "N assets · N hotspots" in the mono font, over the globe. */
export function GlobeStatusLine() {
  const assets = useFleetStore((state) => state.fleet?.satellites.length ?? null);
  const hotspots = useHotspotStore((state) => state.hotspots?.length ?? null);

  return <span className="font-mono text-[11px] leading-4 text-ink-2">{countLine(assets, hotspots)}</span>;
}
